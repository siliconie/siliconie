"""Leases: letting a unit to a tenant, billing its deposit and each month's rent through billing, extra charges,
and ending it, with the deposit given back less what the place keeps."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.billing.interface import api as billing
from siliconie.kernel import Context, jobs, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import ChargePaid, LeaseEnded, LeaseStarted
from .letting import unit
from .ports import as_uuid, now, store, today

BILL = "rentals.rent.bill"
ZERO = Decimal("0")


def lease(ctx: Context, key: Any, *, lock: bool = False) -> e.Lease:
    k = as_uuid(key, "lease") or UUID(int=0)
    x = store().leases.locked(k) if lock else store().leases.get(k)
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_lease")
    return x


def _bill(ctx: Context, x: e.Lease, kind: str, amount: Decimal, due: date, description: str,
          period: str = "") -> e.Charge:
    c = e.Charge(id=new_id(), container_id=x.container_id, lease_id=x.id, kind=kind, amount=amount, due_on=due,
                 period=period, description=description, created_at=now())
    customer: dict[str, Any] = ({"customer": x.tenant_id} if x.tenant_id else
                                {"customer_name": x.tenant_name, "customer_phone": x.tenant_phone,
                                 "customer_email": x.tenant_email})
    made = billing.bill(ctx, {**customer, "currency": x.currency, "due_date": max(due, today(ctx)),
                              "lines": [{"description": description, "quantity": "1", "unit_price": str(amount)}],
                              "notes": description, "source_type": e.SOURCE, "source_id": str(c.id)})
    c.invoice_id, c.invoice_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    store().charges.add(c)
    ctx.changed("rentals.lease", resource=x.id)
    return c


def _unit_name(x: e.Lease) -> str:
    u = store().units.get(x.unit_id)
    p = store().properties.get(u.property_id) if u else None
    return f"{p.name} {u.name}".strip() if p and u else (u.name if u else "")


def _rent(ctx: Context, x: e.Lease, period: str) -> e.Charge | None:
    """Bill a month's rent, once."""
    if x.status != e.ACTIVE or not rules.covers(x.starts_on, x.ends_on, period) or x.rent <= 0:
        return None
    if store().charges.rent_for(x.id, period) is not None:
        return None
    return _bill(ctx, x, e.RENT, x.rent, rules.due_on(period, x.due_day), f"Rent {period}, {_unit_name(x)}",
                 period)


def _plan(ctx: Context, x: e.Lease, period: str) -> None:
    """Bill a month's rent some days before it is due."""
    if x.ends_on is not None and rules.start_of(period) > x.ends_on:
        return
    tz = ZoneInfo(str(ctx.settings("rentals.time_zone") or "Africa/Dar_es_Salaam"))
    lead = int(ctx.settings("rentals.bill_days") or 7)
    at = datetime.combine(rules.due_on(period, x.due_day) - timedelta(days=lead), time(8), tz)
    jobs.schedule(BILL, {"id": str(x.id), "period": period}, container=x.container_id, at=max(at, now()),
                  key=f"{BILL}:{x.id}:{period}")


def start(ctx: Context, unit_id: UUID, given: dict[str, Any]) -> e.Lease:
    u = unit(ctx, unit_id, lock=True)
    if u.status != e.VACANT:
        raise Refused("unit_not_vacant")
    starts = rules.day(given.get("starts_on"), "starts_on")
    ends = rules.day(given["ends_on"], "ends_on") if given.get("ends_on") else None
    if ends is not None and ends < starts:
        raise Rejected("ends_on", "ends_before_it_starts")
    x = e.Lease(id=new_id(), container_id=u.container_id, unit_id=u.id, starts_on=starts, ends_on=ends,
                rent=rules.money(given["rent"], "rent") if given.get("rent") is not None else u.rent,
                deposit=rules.money(given["deposit"], "deposit") if given.get("deposit") is not None else u.deposit,
                due_day=rules.number(given.get("due_day") or min(starts.day, 28), "due_day", 1, 28),
                currency=rules.text(given.get("currency") or ctx.settings("rentals.currency") or "TZS",
                                    "currency", 3).upper(),
                tenant_id=as_uuid(given.get("tenant"), "tenant"),
                tenant_name=rules.text(given.get("tenant_name"), "tenant_name", 120),
                tenant_phone=rules.text(given.get("tenant_phone"), "tenant_phone", 40),
                tenant_email=rules.text(given.get("tenant_email"), "tenant_email", 200),
                created_by=ctx.actor.id, created_at=now())
    if x.tenant_id is None and not x.tenant_name:
        raise Rejected("tenant_name", "required")
    if x.rent <= 0:
        raise Rejected("rent", "out_of_range")
    store().leases.add(x)
    u.status = e.OCCUPIED
    store().units.save(u)
    if x.deposit > 0:
        _bill(ctx, x, e.DEPOSIT, x.deposit, starts, f"Deposit, {_unit_name(x)}")
    first = rules.period_of(starts)
    _rent(ctx, x, first)
    _plan(ctx, x, rules.next_period(first))
    ctx.emit(LeaseStarted(lease=x.id, container=x.container_id, unit=u.id, tenant=x.tenant_id,
                          unit_name=_unit_name(x), starts_on=starts))
    ctx.changed("rentals.lease", resource=x.id)
    return x


def bill_due(ctx: Context, key: UUID, period: str) -> str:
    """The job: bill the month's rent, and plan the next month."""
    x = store().leases.locked(key)
    if x is None or x.status != e.ACTIVE:
        return "skipped"
    with system_context(x.container_id) as there:
        made = _rent(there, x, period)
        _plan(there, x, rules.next_period(period))
    return "billed" if made else "nothing"


def bill_month(ctx: Context, period: str) -> int:
    """Bill a month's rent for every active lease that has none for it yet (catching up, or ahead of time)."""
    p = rules.period(period)
    made = 0
    for x in store().leases.of(ctx.container.id, status=e.ACTIVE):
        if _rent(ctx, store().leases.locked(x.id), p) is not None:
            made += 1
    return made


def charge(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Charge:
    """An extra charge on a lease: water, electricity, a repair the tenant caused."""
    x = lease(ctx, key, lock=True)
    if x.status != e.ACTIVE:
        raise Refused("lease_ended")
    kind = given.get("kind") or e.OTHER
    if kind not in e.EXTRA_KINDS:
        raise Rejected("kind", "invalid_charge_kind")
    amount = rules.money(given.get("amount"), "amount")
    if amount <= 0:
        raise Rejected("amount", "out_of_range")
    due = rules.day(given["due_on"], "due_on") if given.get("due_on") else today(ctx)
    return _bill(ctx, x, kind, amount, due, rules.text(given.get("description"), "description", 200, needed=True))


def _charge(ctx: Context, key: UUID) -> e.Charge:
    c = store().charges.locked(key)
    if c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_charge")
    return c


def void(ctx: Context, key: UUID, reason: str) -> e.Charge:
    c = _charge(ctx, key)
    if c.status != e.BILLED:
        raise Refused("charge_not_open")
    if c.invoice_id and not billing.void(ctx, c.invoice_id, rules.text(reason, "reason", 300, needed=True)):
        raise Refused("charge_has_payments")
    c.status = e.VOID
    store().charges.save(c)
    ctx.changed("rentals.lease", resource=c.lease_id)
    return c


def _paid(c: e.Charge) -> Decimal:
    found = billing.invoice(c.invoice_id) if c.invoice_id else None
    return Decimal(str(found["amount_paid"])) if found else ZERO


def balance(x: e.Lease) -> dict[str, Any]:
    """What a lease billed, what was paid and what is owed, the deposit apart."""
    billed = paid = ZERO
    for c in store().charges.of(x.id):
        if c.status == e.VOID or c.kind == e.DEPOSIT:
            continue
        billed += c.amount
        paid += c.amount if c.status == e.PAID else _paid(c)
    return {"billed": billed, "paid": paid, "owed": billed - paid}


def end(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Lease:
    """End a lease: unpaid rent for months after it ends is called off, the unit is free again, and what was paid of
    the deposit goes back, less what the place keeps. Paid online, it is refunded through billing; else by hand."""
    x = lease(ctx, key, lock=True)
    if x.status != e.ACTIVE:
        raise Refused("lease_ended")
    ended = rules.day(given.get("ended_on") or today(ctx), "ended_on")
    if ended < x.starts_on:
        raise Rejected("ended_on", "ends_before_it_starts")
    keep = rules.money(given.get("keep") or 0, "keep")
    for c in store().charges.of(x.id):
        if c.kind == e.RENT and c.status == e.BILLED and rules.start_of(c.period) > ended and c.invoice_id:
            if billing.void(ctx, c.invoice_id, "The lease ended"):
                c.status = e.VOID
                store().charges.save(c)
    held = sum((_paid(c) if c.status != e.PAID else c.amount for c in store().charges.of(x.id)
                if c.kind == e.DEPOSIT and c.status != e.VOID), ZERO)
    if keep > held:
        raise Rejected("keep", "keep_above_deposit")
    back, note = held - keep, rules.text(given.get("note"), "note", 500)
    if back > 0:
        sent = ZERO
        for c in store().charges.of(x.id):
            if c.kind == e.DEPOSIT and c.invoice_id and sent < back:
                can = billing.refundable(ctx, c.invoice_id)
                if can > 0:
                    billing.refund(ctx, c.invoice_id, min(can, back - sent), "Deposit back")
                    sent += min(can, back - sent)
        if sent < back:
            note = (note + f" Give back {back - sent} of the deposit by hand.").strip()[:500]
    x.status, x.ended_on, x.deposit_kept, x.deposit_returned, x.end_note = e.ENDED, ended, keep, back, note
    store().leases.save(x)
    u = store().units.locked(x.unit_id)
    u.status = e.VACANT
    store().units.save(u)
    ctx.emit(LeaseEnded(lease=x.id, container=x.container_id, unit=u.id, tenant=x.tenant_id,
                        unit_name=_unit_name(x), ended_on=ended, deposit_returned=str(back),
                        deposit_kept=str(keep)))
    ctx.changed("rentals.lease", resource=x.id)
    return x


def invoice_paid(ctx: Context, charge_id: UUID) -> None:
    """Billing says a charge's invoice is paid in full."""
    c = store().charges.locked(charge_id)
    if c is None or c.status != e.BILLED:
        return
    c.status = e.PAID
    store().charges.save(c)
    with system_context(c.container_id) as there:
        there.emit(ChargePaid(charge=c.id, lease=c.lease_id, container=c.container_id, kind=c.kind,
                              period=c.period, amount=str(c.amount)))
