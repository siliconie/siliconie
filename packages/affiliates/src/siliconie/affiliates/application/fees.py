"""The platform's program on its fees: a person who used a code and then makes a top-level place (a business: a
workspace of its own, or a place directly under the platform's root) refers that place, and the platform's fees on
the place's payments earn the affiliate their share."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .commissions import MATURE
from .events import CommissionEarned, PlaceReferred
from .ports import as_uuid, now, store


def platform() -> UUID | None:
    found = containers.root()
    return found.id if found is not None else None


def _program(root: UUID | None) -> e.Program | None:
    found = store().programs.of(root) if root is not None else None
    return found if found is not None and found.active and found.on_fees else None


def _top(root: UUID, place: UUID, parent: UUID | None) -> bool:
    return place != root and parent in (None, root)


def _refer(ctx: Context, root: UUID, program: e.Program, place: UUID, affiliate: e.Affiliate) -> e.Referral:
    at = now()
    item = e.Referral(id=new_id(), container_id=root, buyer=place, affiliate_id=affiliate.id, at=at,
                      expires_at=rules.earns_until(program, at), subject=e.PLACE)
    store().referrals.put(item)
    ctx.emit(PlaceReferred(affiliate=affiliate.id, container=root, place=place))
    return item


def place_made(ctx: Context, place: UUID, parent: UUID | None, creator: UUID | None) -> e.Referral | None:
    """A top-level place made by someone a code brought, while it counted: referred."""
    root = platform()
    if root is None or creator is None or not _top(root, place, parent):
        return None
    program = _program(root)
    came = store().referrals.current(root, creator)
    if program is None or came is None or came.subject != e.PERSON or now() > came.expires_at:
        return None
    affiliate = store().affiliates.get(came.affiliate_id)
    if affiliate is None or affiliate.status != e.APPROVED or affiliate.person == creator:
        return None
    if store().referrals.current(root, place) is not None:
        return None
    return _refer(ctx, root, program, place, affiliate)


def refer(ctx: Context, place: Any, code: str) -> e.Referral:
    """Platform staff say which affiliate referred a top-level place: from now on, for the program's
    ``earn_days``. Replaces who referred it before."""
    program = _program(ctx.container.id) if ctx.container.id == platform() else None
    if program is None:
        raise Refused("no_fee_program")
    target = as_uuid(place)
    found = containers.container_of(target)
    if found is None or not _top(ctx.container.id, target, found.parent):
        raise Rejected("place", "not_a_platform_place")
    affiliate = store().affiliates.by_code(rules.code(code))
    if affiliate is None or affiliate.container_id != ctx.container.id or affiliate.status != e.APPROVED:
        raise Rejected("code", "invalid_affiliate_code")
    return _refer(ctx, ctx.container.id, program, target, affiliate)


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return e.ZERO


def payment_succeeded(ctx: Context, place: UUID, payment: dict[str, Any]) -> e.Commission | None:
    """A payment of a place (or a place under it) succeeded with a fee: if the place was referred to the platform's
    fee program and still earns, the affiliate earns their share of the fee. Once per payment."""
    fee = _decimal(payment.get("fee"))
    root = platform()
    program = _program(root)
    if fee <= 0 or program is None or place == root:
        return None
    chain = [place, *(a.id for a in reversed(containers.ancestors(place)) if a.id != root)]
    s = store()
    at = now()
    referral = next((r for r in (s.referrals.current(root, p) for p in chain)
                     if r is not None and r.subject == e.PLACE), None)
    if referral is None or at > referral.expires_at:
        return None
    affiliate = s.affiliates.get(referral.affiliate_id)
    if affiliate is None or affiliate.status != e.APPROVED:
        return None
    pct = rules.rate(program, affiliate)
    amount = rules.earned(fee, pct)
    if amount <= 0:
        return None
    payment_id = as_uuid(payment["id"])
    item = e.Commission(id=new_id(), container_id=root, affiliate_id=affiliate.id, order_id=payment_id,
                        order_number=str(payment.get("reference") or "")[:40],
                        currency=str(payment.get("currency") or ""), base=fee, percent=pct, amount=amount,
                        buyer=None, matures_at=at + timedelta(days=program.hold_days), created_at=at,
                        source=e.FEE, business=referral.buyer)
    if not s.commissions.add(item):
        return None
    jobs.schedule(MATURE, {"id": str(item.id)}, container=root, at=item.matures_at,
                  key=f"affiliates:mature:{item.id}", max_attempts=3)
    ctx.emit(CommissionEarned(commission=item.id, affiliate=affiliate.id, container=root, order=payment_id,
                              amount=str(amount), currency=item.currency))
    return item
