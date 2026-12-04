"""Secrets and signing keys.

Secrets (OAuth client secrets, payment rail keys) live in one store, encrypted at rest with AES-256-GCM. They are
written through operations and read only in code, through ``ctx.secret("payrails/mpesa")``: no operation ever
returns a secret's value. A secret is resolved like a setting: the nearest container that has one wins, so an
organisation can hold its own keys while others use the platform's.

The master keys come from ``SILICONIE["master_keys"]``: base64 text of 32 random bytes each. The first encrypts;
all of them decrypt, so a key can be rotated: put the new key first, run ``manage.py siliconie_reseal``,
then remove the old key.

Signing keys (for tokens and webhook signatures) are HMAC-SHA256 keys per purpose, kept sealed in the database
and rotated with a grace period during which the old key still verifies.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from .contracts import Contract, Mode, contract, plugin, registry
from .errors import ConfigurationError

NAME = re.compile(r"^[a-z][a-z0-9_]*/[a-z0-9_.\-/]{1,180}$")
PURPOSE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_.\-]{1,90}$")


# Sealing ------------------------------------------------------------------------------------------------------

def _master_keys() -> list[tuple[str, bytes]]:
    from django.conf import settings

    raw = getattr(settings, "SILICONIE", {}).get("master_keys") or []
    keys = []
    for text in raw:
        key = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
        if len(key) != 32:
            raise ConfigurationError("each SILICONIE master key must be 32 random bytes, base64-encoded")
        keys.append((hashlib.sha256(key).hexdigest()[:12], key))
    if not keys:
        raise ConfigurationError("SILICONIE['master_keys'] is not set, so secrets cannot be stored")
    return keys


def seal(plaintext: bytes, context: str) -> str:
    """Encrypt with the current master key. ``context`` binds the result to where it is stored: a sealed value
    copied somewhere else does not open."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    kid, key = _master_keys()[0]
    nonce = os.urandom(12)
    body = AESGCM(key).encrypt(nonce, plaintext, context.encode())
    return f"v1.{kid}.{base64.urlsafe_b64encode(nonce + body).decode()}"


def unseal(token: str, context: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        version, kid, body = token.split(".", 2)
    except ValueError:
        raise ValueError("not a sealed value") from None
    key = dict(_master_keys()).get(kid)
    if version != "v1" or key is None:
        raise ValueError("sealed with an unknown master key")
    raw = base64.urlsafe_b64decode(body)
    try:
        return AESGCM(key).decrypt(raw[:12], raw[12:], context.encode())
    except InvalidTag:
        raise ValueError("the sealed value does not open here") from None


def sealed_with_current_key(token: str) -> bool:
    return token.split(".", 2)[1:2] == [_master_keys()[0][0]]


# Secret store -------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class SecretInfo:
    name: str
    container: UUID
    updated_at: datetime
    updated_by: UUID | None


def secret_name(ref: str) -> str:
    name = ref.removeprefix("secret://")
    if not NAME.match(name):
        raise ValueError("secret_name_expected")
    return name


@contract
class SecretStore(Contract):
    name = "kernel.secret_store"
    mode = Mode.ONE

    def put(self, container: UUID, name: str, value: str, by: UUID | None) -> SecretInfo:
        raise NotImplementedError

    def get(self, container: Any, name: str) -> str | None:
        """The value for ``container`` (a ContainerRef): its own, or the nearest ancestor's."""
        raise NotImplementedError

    def delete(self, container: UUID, name: str) -> bool:
        raise NotImplementedError

    def list(self, container: UUID) -> list[SecretInfo]:
        raise NotImplementedError


def _where(container: UUID, name: str) -> str:
    return f"secret|{container}|{name}"


@plugin("database", default=True)
class DatabaseSecretStore(SecretStore):
    def put(self, container: UUID, name: str, value: str, by: UUID | None) -> SecretInfo:
        from django.utils import timezone

        from .models import SecretValue

        now = timezone.now()
        SecretValue.objects.update_or_create(
            container_id=container, name=name,
            defaults={"sealed": seal(value.encode(), _where(container, name)), "updated_by": by, "updated_at": now})
        return SecretInfo(name, container, now, by)

    def get(self, container: Any, name: str) -> str | None:
        from .models import SecretValue

        rows = {r.container_id: r for r in SecretValue.objects.filter(name=name, container_id__in=container.path)}
        for cid in reversed(container.path):  # nearest first
            row = rows.get(cid)
            if row is not None:
                return unseal(row.sealed, _where(cid, name)).decode()
        return None

    def delete(self, container: UUID, name: str) -> bool:
        from .models import SecretValue

        deleted, _ = SecretValue.objects.filter(container_id=container, name=name).delete()
        return bool(deleted)

    def list(self, container: UUID) -> list[SecretInfo]:
        from .models import SecretValue

        return [SecretInfo(r.name, r.container_id, r.updated_at, r.updated_by)
                for r in SecretValue.objects.filter(container_id=container).order_by("name")]

    def reseal(self) -> int:
        """Re-encrypt every secret with the current master key. Returns how many changed."""
        from django.db import transaction

        from .models import SecretValue

        n = 0
        with transaction.atomic():
            for row in SecretValue.objects.select_for_update().iterator():
                if sealed_with_current_key(row.sealed):
                    continue
                where = _where(row.container_id, row.name)
                row.sealed = seal(unseal(row.sealed, where), where)
                row.save(update_fields=["sealed"])
                n += 1
        return n


def read_secret(container: Any, ref: str) -> str | None:
    return registry.one("kernel.secret_store").get(container, secret_name(ref))


# Signing keys -------------------------------------------------------------------------------------------------

@contract
class SigningKeys(Contract):
    """Signs and verifies data for a purpose, such as ``identity.session`` or ``webhooks.delivery``."""

    name = "kernel.signing_keys"
    mode = Mode.ONE

    def sign(self, purpose: str, data: bytes) -> str:
        raise NotImplementedError

    def verify(self, purpose: str, data: bytes, signature: str) -> bool:
        raise NotImplementedError

    def rotate(self, purpose: str, grace: timedelta = timedelta(days=7)) -> str:
        """Start signing with a new key. The old key keeps verifying for ``grace``. Returns the new key's id."""
        raise NotImplementedError


def _check_purpose(purpose: str) -> None:
    if not PURPOSE.match(purpose):
        raise ValueError(f"{purpose!r} is not a purpose like 'package.name'")


@plugin("database", default=True)
class DatabaseSigningKeys(SigningKeys):
    def _current(self, purpose: str):
        from django.db import IntegrityError, transaction

        from .ids import new_id
        from .models import SigningKey

        key = SigningKey.objects.filter(purpose=purpose, retired_at__isnull=True).order_by("-created_at").first()
        if key is not None:
            return key
        try:
            with transaction.atomic():
                return self._create(purpose, str(new_id()))
        except IntegrityError:  # another process made it first
            return SigningKey.objects.get(purpose=purpose, retired_at__isnull=True)

    def _create(self, purpose: str, kid: str):
        from django.utils import timezone

        from .models import SigningKey

        return SigningKey.objects.create(kid=kid, purpose=purpose, created_at=timezone.now(),
                                         sealed=seal(os.urandom(32), f"key|{purpose}|{kid}"))

    def _secret(self, key) -> bytes:
        return unseal(key.sealed, f"key|{key.purpose}|{key.kid}")

    def sign(self, purpose: str, data: bytes) -> str:
        _check_purpose(purpose)
        key = self._current(purpose)
        mac = hmac.new(self._secret(key), data, hashlib.sha256).digest()
        return f"{key.kid}.{base64.urlsafe_b64encode(mac).decode().rstrip('=')}"

    def verify(self, purpose: str, data: bytes, signature: str) -> bool:
        from django.db.models import Q
        from django.utils import timezone

        from .models import SigningKey

        _check_purpose(purpose)
        kid, _, mac = signature.partition(".")
        key = SigningKey.objects.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()),
                                        kid=kid, purpose=purpose).first()
        if key is None or not mac:
            return False
        expected = base64.urlsafe_b64encode(hmac.new(self._secret(key), data, hashlib.sha256).digest()).decode()
        return hmac.compare_digest(expected.rstrip("="), mac)

    def rotate(self, purpose: str, grace: timedelta = timedelta(days=7)) -> str:
        from django.db import transaction
        from django.utils import timezone

        from .ids import new_id
        from .models import SigningKey

        _check_purpose(purpose)
        now = timezone.now()
        with transaction.atomic():
            SigningKey.objects.select_for_update().filter(purpose=purpose, retired_at__isnull=True).update(
                retired_at=now, expires_at=now + grace)
            return self._create(purpose, str(new_id())).kid


def sign(purpose: str, data: bytes) -> str:
    return registry.one("kernel.signing_keys").sign(purpose, data)


def verify(purpose: str, data: bytes, signature: str) -> bool:
    return registry.one("kernel.signing_keys").verify(purpose, data, signature)


# Digests -----------------------------------------------------------------------------------------------------

def digest(purpose: str, value: str | bytes) -> str:
    """A keyed one-way hash, for looking up tokens and codes without storing them. The key comes from
    ``SECRET_KEY`` and the purpose, so the same value under two purposes gives unrelated digests."""
    from django.conf import settings

    _check_purpose(purpose)
    key = hashlib.sha256(f"siliconie|{purpose}|{settings.SECRET_KEY}".encode()).digest()
    data = value.encode() if isinstance(value, str) else value
    return hmac.new(key, data, hashlib.sha256).hexdigest()
