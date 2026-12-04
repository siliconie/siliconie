"""Ways of proving who you are. Each is a plug-in for ``identity.authenticator``; which ones a container offers
is set by ``identity.methods.first`` and ``identity.methods.second``.

    @plugin("passkey")
    class Passkey(Authenticator):
        factors = frozenset({"first", "second"})
        ...
"""
from __future__ import annotations

from typing import Any, ClassVar

from django.utils import timezone

from siliconie.kernel import Address, Contract, Mode, contract, plugin, registry
from siliconie.kernel.delivery import send
from siliconie.kernel.vault import seal, unseal

from . import totp
from .crypto import keyed_hash, new_code, same
from .identifiers import channel
from .passwords import hash_password, matches
from .models import Challenge, Credential, Identifier, Person


@contract
class Authenticator(Contract):
    name = "identity.authenticator"
    mode = Mode.EACH
    factors: ClassVar[frozenset[str]] = frozenset()  # "first", "second"

    @property
    def method(self) -> str:
        return self.plugin

    def enrolled(self, person: Person) -> bool:
        """Whether this person can prove themselves with this method."""
        raise NotImplementedError

    def begin(self, ctx: Any, challenge: Challenge) -> dict[str, Any]:
        """Start proving: send a code, for example. Returns what the client shows. ``challenge.person`` may be None
        when the identifier is unknown; the answer must look the same."""
        return {}

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        raise NotImplementedError


def authenticator(method: str) -> Authenticator | None:
    for a in registry.active("identity.authenticator"):
        if a.method == method:
            return a
    return None


def _credential(person: Person | None, method: str) -> Credential | None:
    if person is None:
        return None
    return Credential.objects.filter(person=person, method=method, confirmed=True).first()


@plugin("password")
class PasswordAuthenticator(Authenticator):
    factors = frozenset({"first"})

    def enrolled(self, person: Person) -> bool:
        return _credential(person, "password") is not None

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        cred = _credential(challenge.person, "password")
        ok = matches(proof or "", cred.data.get("hash") if cred else None)
        if ok and cred is not None and not cred.data.get("hash", "").startswith("argon2"):
            cred.data = {"hash": hash_password(proof)}  # upgrade an imported hash
            cred.save(update_fields=["data"])
        return ok


class _Code(Authenticator):
    """A six-digit code sent to a verified identifier of one kind."""

    kind: ClassVar[str] = ""
    factors = frozenset({"first", "second"})
    template = "identity.code"

    def _target(self, challenge: Challenge) -> Identifier | None:
        if challenge.identifier is not None and challenge.identifier.kind == self.kind:
            return challenge.identifier if challenge.identifier.verified_at or challenge.purpose == "verify" else None
        if challenge.person is None:
            return None
        return challenge.person.identifiers.filter(kind=self.kind, verified_at__isnull=False).order_by("created_at").first()

    def enrolled(self, person: Person) -> bool:
        return person.identifiers.filter(kind=self.kind, verified_at__isnull=False).exists()

    def begin(self, ctx: Any, challenge: Challenge) -> dict[str, Any]:
        code = new_code()
        challenge.code_hash = keyed_hash(f"code|{challenge.id}", code)
        challenge.save(update_fields=["code_hash"])
        target = self._target(challenge)
        if target is not None:
            send(ctx, Address(channel(self.kind), target.value), self.template, {"code": code}, sensitive=True)
        return {"sent": channel(self.kind)}

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        if not challenge.code_hash or self._target(challenge) is None:
            same(keyed_hash("code|x", proof or ""), keyed_hash("code|y", ""))  # the same work either way
            return False
        return same(keyed_hash(f"code|{challenge.id}", (proof or "").strip()), challenge.code_hash)


@plugin("email_code")
class EmailCode(_Code):
    kind = "email"


@plugin("sms_code")
class SmsCode(_Code):
    kind = "phone"


TOTP_CONTEXT = "identity.totp"


@plugin("totp")
class AuthenticatorApp(Authenticator):
    factors = frozenset({"second"})

    def enrolled(self, person: Person) -> bool:
        return _credential(person, "totp") is not None

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        cred = _credential(challenge.person, "totp")
        return cred is not None and confirm_totp(cred, proof)


def start_totp(person: Person) -> tuple[Credential, str]:
    """A new, unconfirmed authenticator-app credential and its secret, which is shown once."""
    secret = totp.new_secret()
    Credential.objects.filter(person=person, method="totp", confirmed=False).delete()
    if Credential.objects.filter(person=person, method="totp").exists():
        from siliconie.kernel import Conflict

        raise Conflict(code="already_enrolled")
    cred = Credential.objects.create(person=person, method="totp", confirmed=False, created_at=timezone.now(),
                                     data={"sealed": seal(secret.encode(), f"{TOTP_CONTEXT}|{person.id}"),
                                           "last": -1})
    return cred, secret


def confirm_totp(cred: Credential, code: str) -> bool:
    secret = unseal(cred.data["sealed"], f"{TOTP_CONTEXT}|{cred.person_id}").decode()
    counter = totp.verify(secret, code, last_counter=int(cred.data.get("last", -1)))
    if counter is None:
        return False
    cred.data = {**cred.data, "last": counter}
    cred.last_used_at = timezone.now()
    cred.save(update_fields=["data", "last_used_at"])
    return True


@plugin("recovery_code")
class RecoveryCode(Authenticator):
    factors = frozenset({"second"})

    def enrolled(self, person: Person) -> bool:
        cred = _credential(person, "recovery_code")
        return cred is not None and bool(cred.data.get("hashes"))

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        cred = _credential(challenge.person, "recovery_code")
        wanted = keyed_hash(f"recovery|{challenge.person_id}", (proof or "").strip().replace("-", "").lower())
        if cred is None:
            return False
        hashes = list(cred.data.get("hashes", []))
        for h in hashes:
            if same(h, wanted):
                hashes.remove(h)  # each code works once
                cred.data = {"hashes": hashes}
                cred.last_used_at = timezone.now()
                cred.save(update_fields=["data", "last_used_at"])
                return True
        return False


def new_recovery_codes(person: Person, count: int = 10) -> list[str]:
    import secrets

    codes = [secrets.token_hex(5) for _ in range(count)]
    hashes = [keyed_hash(f"recovery|{person.id}", c) for c in codes]
    Credential.objects.update_or_create(person=person, method="recovery_code",
                                        defaults={"data": {"hashes": hashes}, "confirmed": True,
                                                  "created_at": timezone.now()})
    return [f"{c[:5]}-{c[5:]}" for c in codes]
