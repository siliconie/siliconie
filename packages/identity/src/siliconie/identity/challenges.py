"""Challenges: sign-ins, sign-ups, verifications, recoveries and step-ups in progress."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import Invalid, Limited, Unauthenticated, registry

from .crypto import keyed_hash
from .models import Challenge


def new(ctx: Any, purpose: str, method: str, **fields: Any) -> Challenge:
    now = timezone.now()
    lifetime = int(ctx.settings("identity.code.lifetime"))
    return Challenge.objects.create(purpose=purpose, method=method, audience=ctx.audience or "member",
                                    created_at=now, expires_at=now + timedelta(seconds=lifetime), **fields)


def load(challenge_id: UUID, purposes: set[str]) -> Challenge:
    ch = (Challenge.objects.select_related("person", "identifier", "session")
          .filter(id=challenge_id, purpose__in=purposes, used_at__isnull=True).first())
    if ch is None or ch.expires_at <= timezone.now():
        raise Invalid(fields={"challenge": "invalid_or_expired"})
    return ch


def attempt(ctx: Any, ch: Challenge) -> None:
    """Count a proof attempt. Counted outside the transaction, so a failed attempt is remembered even though the
    operation's changes are rolled back."""
    limit = int(ctx.settings("identity.code.attempts"))
    if not registry.one("kernel.rate_limiter").hit(f"identity.challenge|{ch.id}", limit, 86400):
        raise Limited(code="too_many_attempts")


def throttle(ctx: Any, value: str) -> None:
    """Slow down attempts on one identifier, whoever makes them. Never locks the person out."""
    if not registry.one("kernel.rate_limiter").hit(f"identity.identifier|{keyed_hash('throttle', value)}", 10, 900):
        raise Limited()


def failed() -> Unauthenticated:
    return Unauthenticated(code="proof_failed")


def used(ch: Challenge) -> None:
    ch.used_at = timezone.now()
    ch.save(update_fields=["used_at"])
