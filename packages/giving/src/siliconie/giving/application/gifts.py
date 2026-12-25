"""Gifts: recorded by staff, or given online through payments; receipts, voiding, and pledges' progress."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import GiftRecorded, GiftVoided, PledgeFulfilled
from .funds import fund
from .ports import as_uuid, checkout, now, store, today

EXPIRE = "giving.gift.expire"
HOLD_MINUTES = 30


def _currency(ctx: Context) -> str:
    return str(ctx.settings("giving.currency") or "TZS")


def _pledge_of(ctx: Context, key: Any, person: UUID | None, f: e.Fund) -> UUID | None:
    k = as_uuid(key, "pledge")
    if k is None:
        return None
    p = store().pledges.get(k)
    if p is None or p.container_id != ctx.container.id or p.status != e.ACTIVE:
        raise Rejected("pledge", "no_such_open_pledge")
    if p.person_id != person or p.fund_id != f.id:
        raise Rejected("pledge", "pledge_of_someone_else")
    return p.id


def _record(ctx: Context, g: e.Gift) -> None:
    """A gift counts: it gets its receipt number, its giver is thanked and its pledge moves on."""
    g.status, g.recorded_at = e.RECORDED, now()
    year = g.given_on.year
    g.receipt_number = rules.number(str(ctx.settings("giving.receipt_prefix") or "R"),
                                    store().counters.take(g.container_id, e.RECEIPT, year), year)
    store().gifts.save(g)
    f = store().funds.get(g.fund_id)
    ctx.emit(GiftRecorded(gift=g.id, container=g.container_id, person=g.person_id, fund=f.id, fund_name=f.name,
                          amount=str(g.amount), currency=g.currency, receipt=g.receipt_number))
    if g.pledge_id:
        _progress(ctx, g.pledge_id)


def given(pledge: e.Pledge) -> Decimal:
    return sum((g.amount for g in store().gifts.of(pledge.container_id, pledge=pledge.id, status=e.RECORDED)),
               Decimal("0.00"))


def _progress(ctx: Context, key: UUID) -> None:
    p = store().pledges.locked(key)
    if p is None or p.status != e.ACTIVE or given(p) < p.total:
        return
    p.status, p.fulfilled_on = e.FULFILLED, today(ctx)
    store().pledges.save(p)
    f = store().funds.get(p.fund_id)
    ctx.emit(PledgeFulfilled(pledge=p.id, container=p.container_id, person=p.person_id, fund_name=f.name,
                             total=str(p.total)))


def record(ctx: Context, data: dict[str, Any]) -> e.Gift:
    """Staff record a gift given by hand: cash, a bank transfer, a cheque."""
    f = fund(ctx, data.get("fund"))
    method = data.get("method") or "cash"
    if method not in e.METHODS:
        raise Rejected("method", "invalid_giving_method")
    person = as_uuid(data.get("person"), "person")
    g = e.Gift(id=new_id(), container_id=ctx.container.id, fund_id=f.id, amount=rules.amount(data.get("amount")),
               currency=_currency(ctx), given_on=rules.day(data.get("given_on") or today(ctx), "given_on"),
               method=method, person_id=person, donor_name=rules.text(data.get("donor_name"), "donor_name", 120),
               anonymous=bool(data.get("anonymous")), reference=rules.text(data.get("reference"), "reference", 100),
               note=rules.text(data.get("note"), "note", 500), status=e.PENDING, recorded_by=ctx.actor.id,
               created_at=now())
    if g.given_on > today(ctx):
        raise Rejected("given_on", "given_in_the_future")
    g.pledge_id = _pledge_of(ctx, data.get("pledge"), person, f)
    store().gifts.add(g)
    _record(ctx, g)
    ctx.changed("giving.gift", resource=g.id)
    return g


def give(ctx: Context, data: dict[str, Any]) -> tuple[e.Gift, str]:
    """Someone gives online, through payments."""
    f = fund(ctx, data.get("fund"))
    if f.status != e.ACTIVE or not f.online:
        raise Refused("no_such_fund")
    how = checkout()
    if how is None:
        raise Refused("online_giving_unavailable")
    g = e.Gift(id=new_id(), container_id=ctx.container.id, fund_id=f.id, amount=rules.amount(data.get("amount")),
               currency=_currency(ctx), given_on=today(ctx), method=e.ONLINE, person_id=ctx.actor.id,
               anonymous=bool(data.get("anonymous")), note=rules.text(data.get("note"), "note", 500),
               status=e.PENDING, created_at=now())
    g.pledge_id = _pledge_of(ctx, data.get("pledge"), ctx.actor.id, f)
    store().gifts.add(g)
    account = rules.text(data.get("account"), "account", 100, needed=True)
    started = how.start(ctx, g.amount, g.currency, account, reference=str(g.id), description=f"Gift to {f.name}"[:100],
                        method=str(data.get("method") or ""), network=str(data.get("network") or ""),
                        person=ctx.actor.id, payer=data.get("payer"), return_url=str(data.get("return_url") or ""))
    g.payment_id = as_uuid(started.get("id"), "payment")
    store().gifts.save(g)
    if started.get("status") == "succeeded":
        _record(ctx, g)
    elif started.get("status") == "failed":
        g.status, g.note = e.FAILED, str(started.get("detail") or "payment failed")[:500]
        store().gifts.save(g)
    else:
        jobs.schedule(EXPIRE, {"id": str(g.id)}, container=g.container_id, at=now() + timedelta(hours=24),
                      key=f"{EXPIRE}:{g.id}")
    ctx.changed("giving.gift", resource=g.id)
    return g, str(started.get("next_url") or "")


def paid(ctx: Context, key: UUID) -> None:
    g = store().gifts.locked(key)
    if g is not None and g.status in (e.PENDING, e.FAILED):
        with system_context(g.container_id) as there:
            _record(there, g)


def unpaid(ctx: Context, key: UUID, detail: str = "") -> None:
    g = store().gifts.locked(key)
    if g is not None and g.status == e.PENDING:
        g.status, g.note = e.FAILED, (detail or "payment failed")[:500]
        store().gifts.save(g)


def expire(ctx: Context, key: UUID) -> str:
    g = store().gifts.locked(key)
    if g is None or g.status != e.PENDING:
        return "skipped"
    g.status, g.note = e.FAILED, "the payment never came through"
    store().gifts.save(g)
    return "lapsed"


def gift(ctx: Context, key: Any) -> e.Gift:
    g = store().gifts.get(as_uuid(key, "gift") or UUID(int=0))
    if g is None or g.container_id != ctx.container.id:
        raise Refused("no_such_gift")
    return g


def void(ctx: Context, key: Any, reason: str) -> e.Gift:
    """A wrong gift is voided, never changed; enter it again if need be. Its receipt number stays used. Money given
    online is refunded where payments can."""
    g = store().gifts.locked(gift(ctx, key).id)
    if g.status != e.RECORDED:
        raise Refused("gift_not_recorded")
    g.status, g.voided_by, g.voided_at = e.VOIDED, ctx.actor.id, now()
    g.void_reason = rules.text(reason, "reason", 300, needed=True)
    if g.payment_id is not None:
        how = checkout()
        if how is None or not how.refund(ctx, g.payment_id):
            g.void_reason = (g.void_reason + " (refund it by hand)")[:300]
    store().gifts.save(g)
    ctx.emit(GiftVoided(gift=g.id, container=g.container_id, receipt=g.receipt_number, reason=g.void_reason))
    ctx.changed("giving.gift", resource=g.id)
    return g


def totals(ctx: Context, since: date | None, until: date | None) -> dict[str, Any]:
    gifts = store().gifts.of(ctx.container.id, since=since, until=until, status=e.RECORDED)
    names = {f.id: f.name for f in store().funds.of(ctx.container.id)}
    return {"total": sum((g.amount for g in gifts), Decimal("0")), "gifts": len(gifts),
            "givers": len({g.person_id for g in gifts if g.person_id}), "by_fund": rules.by_fund(gifts, names),
            "by_method": [{"method": m, "amount": sum((g.amount for g in gifts if g.method == m), Decimal("0"))}
                          for m in sorted({g.method for g in gifts})]}


def is_member(ctx: Context) -> bool:
    return containers.is_member(ctx.actor.id, ctx.container.id, through_ancestors=True)


def post_count(ctx: Context, sheet: dict[str, Any], lines: list[dict[str, Any]]) -> None:
    """A signed-off cash count sheet: one anonymous gift for each line, to its fund."""
    sheet_id = as_uuid(sheet["id"], "sheet")
    for x in lines:
        f = fund(ctx, x["target_id"])
        method = x["method"] if x["method"] in e.METHODS else "other"
        g = e.Gift(id=new_id(), container_id=ctx.container.id, fund_id=f.id, amount=Decimal(str(x["amount"])),
                   currency=str(sheet.get("currency") or _currency(ctx)), given_on=sheet["counted_on"],
                   method=method, anonymous=True, reference=str(sheet["number"]),
                   note=str(x.get("label") or "")[:500], status=e.PENDING, sheet_id=sheet_id,
                   recorded_by=ctx.actor.id, created_at=now())
        if g.amount <= 0:
            continue
        store().gifts.add(g)
        _record(ctx, g)


def unpost_count(ctx: Context, sheet: dict[str, Any]) -> None:
    """A signed-off sheet was voided: its gifts are voided too."""
    for g in store().gifts.of(ctx.container.id, sheet=as_uuid(sheet["id"], "sheet"), status=e.RECORDED):
        void(ctx, g.id, f"Count sheet {sheet['number']} was voided")
