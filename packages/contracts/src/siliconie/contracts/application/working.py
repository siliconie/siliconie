"""The contractor's side. ``own`` says who acts: the caller as themself, or the place they act for."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain.errors import Refused
from . import agreements, certificates, changes
from .ports import as_uuid, store


def _who(ctx: Context, own: bool) -> tuple[UUID | None, UUID | None]:
    return (None, ctx.actor.id) if own else (ctx.container.id, None)


def listed(ctx: Context, own: bool, after: str | None, limit: int) -> list[e.Contract]:
    return store().contracts.of_contractor(*_who(ctx, own), after, limit)


def get(ctx: Context, contract_id: Any, own: bool, *, lock: bool = False) -> e.Contract:
    """One of the contractor's that was sent to them. A draft shows again once it is sent."""
    key = as_uuid(contract_id, "no_such_contract")
    found = store().contracts.locked(key) if lock else store().contracts.get(key)
    if found is None or (found.place_id, found.person_id if own else None) != _who(ctx, own) \
            or found.sent_at is None or found.status in (e.DRAFT, e.APPROVING):
        raise Refused("no_such_contract")
    return found


def answer(ctx: Context, contract_id: Any, accept: bool, reason: str, own: bool) -> None:
    c = get(ctx, contract_id, own, lock=True)
    if accept:
        agreements.accept(ctx, c)
    else:
        agreements.send_back(ctx, c, reason)


def answer_change(ctx: Context, contract_id: Any, change_id: Any, agree: bool, reason: str, own: bool) -> e.Contract:
    c = get(ctx, contract_id, own, lock=True)
    if not sees_change(changes.get(c, change_id)):
        raise Refused("no_such_contract_change")
    changes.answer(ctx, c, change_id, agree, reason)
    return c


def sees_change(x: e.Change) -> bool:
    """Once it was approved and offered."""
    return x.status in (e.OFFERED, e.AGREED) or (x.status == e.REFUSED and bool(x.answer))


def sees(cert: e.Certificate) -> bool:
    """Their own claims, and whatever is certified."""
    return cert.by_contractor or cert.status == e.CERTIFIED


def certificate(ctx: Context, contract_id: Any, certificate_id: Any, own: bool) -> tuple[e.Contract, e.Certificate]:
    c = get(ctx, contract_id, own)
    cert = certificates.get(c, certificate_id)
    if not sees(cert):
        raise Refused("no_such_certificate")
    return c, cert


def claim(ctx: Context, contract_id: Any, own: bool) -> tuple[e.Contract, e.Certificate]:
    c = get(ctx, contract_id, own, lock=True)
    return c, certificates.claim(c)


def save(ctx: Context, contract_id: Any, certificate_id: Any, given: dict[str, Any], own: bool
         ) -> tuple[e.Contract, e.Certificate]:
    c = get(ctx, contract_id, own, lock=True)
    return c, certificates.claim_save(ctx, c, certificate_id, given)


def submit(ctx: Context, contract_id: Any, certificate_id: Any, own: bool) -> tuple[e.Contract, e.Certificate]:
    c = get(ctx, contract_id, own, lock=True)
    return c, certificates.claim_submit(ctx, c, certificate_id)


def remove(ctx: Context, contract_id: Any, certificate_id: Any, own: bool) -> None:
    certificates.claim_remove(get(ctx, contract_id, own, lock=True), certificate_id)
