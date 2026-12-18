"""Paying affiliates what they are owed: the place records what it sent, and every commission ready in that
currency goes with it, adjustments included."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import PayoutRecorded
from .ports import now, store


def record(ctx: Context, affiliate_id: UUID, currency: str, method: str, reference: str = "",
           note: str = "") -> e.Payout:
    if method not in e.METHODS:
        raise Rejected("method", "invalid_payout_method")
    s = store()
    affiliate = s.affiliates.locked(affiliate_id)  # one payout at a time per affiliate
    if affiliate is None or affiliate.container_id != ctx.container.id:
        raise Refused("no_such_affiliate")
    currency = (currency or "").strip().upper()
    rows = s.commissions.approved_unpaid(affiliate.id, currency)
    amount = sum((r.amount for r in rows), e.ZERO)
    if amount <= 0:
        raise Refused("nothing_to_pay")
    item = e.Payout(id=new_id(), container_id=ctx.container.id, affiliate_id=affiliate.id, currency=currency,
                    amount=amount, method=method, reference=(reference or "").strip()[:120],
                    note=(note or "").strip()[:300], commissions=[r.id for r in rows], created_by=ctx.actor.id,
                    created_at=now())
    s.payouts.add(item)
    for r in rows:
        r.status = e.PAID
        r.payout_id = item.id
        s.commissions.save(r)
    ctx.emit(PayoutRecorded(payout=item.id, affiliate=affiliate.id, container=ctx.container.id,
                            amount=str(amount), currency=currency))
    return item


def listed(ctx: Context, affiliate: UUID | None, after: str | None, limit: int) -> list[e.Payout]:
    return store().payouts.page(ctx.container.id, affiliate, after, limit)


def of(affiliate_id: UUID) -> list[dict[str, Any]]:
    return [{"id": p.id, "amount": str(p.amount), "currency": p.currency, "method": p.method,
             "reference": p.reference, "at": p.created_at} for p in store().payouts.of_affiliate(affiliate_id)]
