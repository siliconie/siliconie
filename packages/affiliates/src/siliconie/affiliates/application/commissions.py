"""Commissions: earned when a referred buyer pays, waiting out returns, following refunds and cancellations."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import CommissionEarned
from .ports import as_uuid, now, store

MATURE = "affiliates.commission.mature"
CENTS = Decimal("0.00")


def _when(value: Any) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return e.ZERO


def paid(ctx: Context, order: dict[str, Any]) -> e.Commission | None:
    """A paid order: when its buyer was referred to the place, the affiliate earns their share of the goods,
    after discounts and without delivery. Once per order."""
    s = store()
    order_id = as_uuid(order["id"])
    if s.commissions.of_order(order_id):
        return None
    place, buyer = as_uuid(order["place"]), as_uuid(order["buyer"])
    at = now()
    referral = s.referrals.current(place, buyer)
    if not rules.counts(referral, _when(order.get("placed_at")), at):
        return None
    assert referral is not None
    affiliate = s.affiliates.get(referral.affiliate_id)
    program = s.programs.of(place)
    if affiliate is None or program is None or affiliate.status != e.APPROVED or affiliate.person == buyer:
        return None
    pct = rules.rate(program, affiliate)
    base = _decimal(order.get("subtotal")) - _decimal(order.get("discount"))
    amount = rules.earned(base, pct)
    if amount <= 0:
        return None
    item = e.Commission(id=new_id(), container_id=place, affiliate_id=affiliate.id, order_id=order_id,
                        order_number=str(order.get("number") or ""), currency=str(order.get("currency") or ""),
                        base=base, percent=pct, amount=amount, buyer=buyer,
                        matures_at=at + timedelta(days=program.hold_days), created_at=at)
    if not s.commissions.add(item):
        return None  # another delivery of the same event won
    jobs.schedule(MATURE, {"id": str(item.id)}, container=place, at=item.matures_at,
                  key=f"affiliates:mature:{item.id}", max_attempts=3)
    ctx.emit(CommissionEarned(commission=item.id, affiliate=affiliate.id, container=place, order=order_id,
                              amount=str(amount), currency=item.currency))
    return item


def follow(ctx: Context, order: dict[str, Any], cancelled: bool = False) -> None:
    """An order was refunded or called off: its commission shrinks to the share refunds left, or to nothing.
    Before payout the commission itself changes; after, a negative adjustment waits for the next payout."""
    s = store()
    rows = s.commissions.of_order(as_uuid(order["id"]))
    main = next((r for r in rows if not r.adjustment), None)
    if main is None or main.status == e.REJECTED:
        return
    first = rules.earned(main.base, main.percent)
    target = rules.owed_now(_decimal(order.get("total")), _decimal(order.get("refunded")),
                            cancelled or order.get("status") == "cancelled", first)
    current = sum((r.amount for r in rows if r.status not in (e.REJECTED, e.REVERSED)), e.ZERO)
    diff = target - current
    if diff == 0:
        return
    at = now()
    if main.status in e.OPEN:
        main.amount = max(e.ZERO, main.amount + diff)
        if main.amount == 0:
            main.status = e.REVERSED
            main.decided_at = at
            main.note = "Order called off" if cancelled else "Refunded in full"
        s.commissions.save(main)
        return
    s.commissions.add(e.Commission(
        id=new_id(), container_id=main.container_id, affiliate_id=main.affiliate_id, order_id=main.order_id,
        order_number=main.order_number, currency=main.currency, base=e.ZERO, percent=main.percent, amount=diff,
        buyer=main.buyer, status=e.APPROVED, adjustment=True, note="Refund after payout", matures_at=at,
        created_at=at, decided_at=at))


def mature(ctx: Context, commission_id: Any) -> e.Commission | None:
    """A commission that waited out returns may now be paid."""
    s = store()
    item = s.commissions.locked(as_uuid(commission_id))
    if item is None or item.status != e.PENDING:
        return item
    if item.matures_at and item.matures_at > now():
        return item
    item.status = e.APPROVED
    item.decided_at = now()
    s.commissions.save(item)
    program = s.programs.of(item.container_id)
    if program is not None and program.to_wallet:
        from .payouts import to_wallet

        to_wallet(ctx, item.affiliate_id, item.currency)
        return s.commissions.get(item.id)
    return item


def find(ctx: Context, commission_id: UUID) -> e.Commission:
    found = store().commissions.get(commission_id)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_commission")
    return found


def reject(ctx: Context, commission_id: UUID, note: str) -> e.Commission:
    """The place refuses a commission it has not paid, saying why, such as an order made to earn one."""
    s = store()
    find(ctx, commission_id)
    item = s.commissions.locked(commission_id)
    assert item is not None
    if item.status not in e.OPEN or item.adjustment:
        raise Refused("commission_not_open")
    item.status = e.REJECTED
    item.note = (note or "").strip()[:300]
    item.decided_at = now()
    s.commissions.save(item)
    return item


def listed(ctx: Context, affiliate: UUID | None, status: str, after: str | None, limit: int) -> list[e.Commission]:
    return store().commissions.page(ctx.container.id, affiliate, status, after, limit)


def totals(affiliate_id: UUID) -> list[dict[str, Any]]:
    """Per currency: waiting out returns, ready to be paid, and paid."""
    by: dict[str, dict[str, Decimal]] = {}
    for r in store().commissions.of_affiliate(affiliate_id):
        found = by.setdefault(r.currency, {"pending": CENTS, "owed": CENTS, "paid": CENTS})
        if r.status == e.PENDING:
            found["pending"] += r.amount
        elif r.status == e.APPROVED:
            found["owed"] += r.amount
        elif r.status == e.PAID:
            found["paid"] += r.amount
    return [{"currency": c, **{k: str(v) for k, v in v.items()}} for c, v in sorted(by.items())]
