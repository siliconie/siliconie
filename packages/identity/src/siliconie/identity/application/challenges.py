"""Challenges: sign-ins, sign-ups, verifications, recoveries and step-ups in progress."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Address, Invalid, Limited, Unauthenticated, registry
from siliconie.kernel.delivery import send
from siliconie.kernel.ids import new_id

from ..domain.codes import new_code, new_token, same
from ..domain.entities import Challenge
from ..domain.identifiers import channel
from .ports import digest, now, store


def new(ctx: Any, purpose: str, method: str, *, person: UUID | None = None, identifier: UUID | None = None,
        session: UUID | None = None, data: dict[str, Any] | None = None) -> Challenge:
    at = now()
    lifetime = int(ctx.settings("identity.code.lifetime"))
    ch = Challenge(id=new_id(), purpose=purpose, method=method, created_at=at,
                   expires_at=at + timedelta(seconds=lifetime), person_id=person, identifier_id=identifier,
                   session_id=session, audience=ctx.audience or "member", data=data or {})
    store().challenges.add(ch)
    return ch


def load(challenge_id: UUID, purposes: set[str]) -> Challenge:
    ch = store().challenges.get(challenge_id, purposes)
    if ch is None or not ch.open(now()):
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
    if not registry.one("kernel.rate_limiter").hit(f"identity.identifier|{digest('throttle', value)}", 10, 900):
        raise Limited()


def failed() -> Unauthenticated:
    return Unauthenticated(code="proof_failed")


def used(ch: Challenge) -> None:
    ch.used_at = now()
    store().challenges.save(ch)


# Codes ------------------------------------------------------------------------------------------------------

def _code_hash(ch: Challenge, code: str) -> str:
    return digest("code", f"{ch.id}|{code}")


def set_code(ch: Challenge, code: str) -> None:
    ch.code_hash = _code_hash(ch, code)
    store().challenges.save(ch)


def code_matches(ch: Challenge, code: str) -> bool:
    """Whether a typed code is the challenge's. The same work is done when it has none."""
    wanted = _code_hash(ch, (code or "").strip())
    return same(wanted, ch.code_hash) and bool(ch.code_hash)


def send_code(ctx: Any, ch: Challenge, kind: str, value: str, deliver: bool, otherwise: str = "") -> dict[str, Any]:
    """Keep a code's digest and send the code, or, when ``deliver`` is false, send ``otherwise`` (or nothing) and
    keep a digest nobody can match. The answer is the same."""
    code = new_code()
    set_code(ch, code if deliver else new_token())
    to = Address(channel(kind), value)
    if deliver:
        send(ctx, to, "identity.code", {"code": code}, sensitive=True)
    elif otherwise:
        send(ctx, to, otherwise, {}, sensitive=True)
    return {"sent": channel(kind)}
