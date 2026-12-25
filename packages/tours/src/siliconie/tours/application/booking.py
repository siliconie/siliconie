"""Travellers' bookings: seats on a departure, the deposit and balance billed through billing, confirmation once
the deposit is paid, cancellation by the policy, and departures run or called off."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.billing.interface import api as billing
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import touring
from .events import Changed, DepartureCancelled, Requested
from .ports import as_uuid, now, store, today

EXPIRE = "tours.booking.expire"
ZERO = Decimal("0.00")


def booking(ctx: Context, key: Any, *, lock: bool = False, person: UUID | None = None) -> e.Booking:
    k = as_uuid(key, "booking") or UUID(int=0)
    x = store().bookings.locked(k) if lock else store().bookings.get(k)
    if x is None or x.container_id != ctx.container.id or (person is not None and x.person_id != person):
        raise Refused("no_such_tour_booking")
    return x


def _title(x: e.Booking) -> str:
    t = store().tours.get(x.tour_id)
    return t.title if t else ""


def _tell(ctx: Context, x: e.Booking, note: str = "") -> None:
    ctx.emit(Changed(booking=x.id, container=x.container_id, person=x.person_id, reference=x.reference,
                     tour_title=_title(x), status=x.status, note=note))


def book(ctx: Context, key: Any, given: dict[str, Any]) -> e.Booking:
    d = touring.departure(ctx, key, lock=True)
    t = store().tours.get(d.tour_id)
    if t is None or t.status != e.PUBLISHED or d.status != e.SCHEDULED or d.starts_on <= today(ctx):
        raise Refused("departure_not_open")
    adults = rules.whole(given.get("adults", 1), "adults", 1, 500)
    children = rules.whole(given.get("children", 0), "children", 0, 500)
    people = adults + children
    if people > t.group_max:
        raise Rejected("adults", "group_too_big")
    if people > touring.seats_left(d):
        raise Refused("not_enough_seats")
    travellers = rules.travellers(given.get("travellers"), people)
    if t.min_age is not None and any(p["age"] is not None and p["age"] < t.min_age for p in travellers):
        raise Rejected("travellers", "traveller_too_young")
    adult, child = touring.price_of(t, d)
    total = (adult * adults + child * children).quantize(Decimal("0.01"))
    year = today(ctx).year
    x = e.Booking(id=new_id(), container_id=d.container_id,
                  reference=f"TR-{year}-{store().bookings.count(d.container_id, year) + 1:04d}",
                  tour_id=t.id, departure_id=d.id, person_id=ctx.actor.id, adults=adults, children=children,
                  currency=t.currency, total=total, deposit=rules.share(total, t.deposit_percent),
                  contact_name=rules.text(given.get("contact_name"), "contact_name", 120),
                  contact_phone=rules.text(given.get("contact_phone"), "contact_phone", 30),
                  contact_email=rules.text(given.get("contact_email"), "contact_email", 200),
                  travellers=travellers, requests=rules.text(given.get("requests"), "requests", 2000),
                  policy=list(t.cancellation), created_at=now())
    store().bookings.add(x)
    if t.booking_mode == e.INSTANT:
        _bill(ctx, x, t, d)
    else:
        ctx.emit(Requested(booking=x.id, container=x.container_id, reference=x.reference, tour_title=t.title))
    ctx.changed("tours.booking", resource=x.id)
    return x


def _invoice(ctx: Context, x: e.Booking, part: str, amount: Decimal, due: Any, what: str) -> dict[str, Any]:
    return billing.bill(ctx, {"customer": x.person_id, "currency": x.currency, "due_date": max(due, today(ctx)),
                              "lines": [{"description": what, "quantity": "1", "unit_price": str(amount)}],
                              "notes": f"{x.reference}: {what}", "source_type": e.SOURCE,
                              "source_id": f"{x.id}:{part}"})


def _bill(ctx: Context, x: e.Booking, t: e.Tour, d: e.Departure) -> None:
    """Bill the deposit now and the balance before setting off. With no deposit, it's confirmed at once."""
    balance = x.total - x.deposit
    if x.deposit > 0:
        made = _invoice(ctx, x, "deposit", x.deposit, today(ctx), f"Deposit for {t.title}, {d.starts_on}")
        x.deposit_invoice, x.deposit_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    if balance > 0:
        made = _invoice(ctx, x, "balance", balance, d.starts_on - timedelta(days=t.balance_due_days),
                        f"Balance for {t.title}, {d.starts_on}")
        x.balance_invoice, x.balance_token = as_uuid(made["id"], "invoice"), str(made.get("token") or "")
    if x.deposit > 0:
        x.status, x.hold_until = e.HELD, now() + timedelta(hours=t.hold_hours)
        jobs.schedule(EXPIRE, {"id": str(x.id)}, container=x.container_id, at=x.hold_until, key=f"{EXPIRE}:{x.id}")
    else:
        x.status, x.confirmed_at = e.CONFIRMED, now()
    store().bookings.save(x)
    _tell(ctx, x)


def accept(ctx: Context, key: Any, note: str = "") -> e.Booking:
    x = booking(ctx, key, lock=True)
    if x.status != e.REQUESTED:
        raise Refused("tour_booking_not_requested")
    x.decision_note = rules.text(note, "note", 500)
    _bill(ctx, x, store().tours.get(x.tour_id), store().departures.get(x.departure_id))
    ctx.changed("tours.booking", resource=x.id)
    return x


def decline(ctx: Context, key: Any, note: str) -> e.Booking:
    x = booking(ctx, key, lock=True)
    if x.status != e.REQUESTED:
        raise Refused("tour_booking_not_requested")
    x.status, x.decision_note = e.DECLINED, rules.text(note, "note", 500, needed=True)
    store().bookings.save(x)
    _tell(ctx, x, x.decision_note)
    ctx.changed("tours.booking", resource=x.id)
    return x


def _paid(invoice: UUID | None) -> Decimal:
    found = billing.invoice(invoice) if invoice else None
    return Decimal(str(found["amount_paid"])) if found else ZERO


def paid(x: e.Booking) -> Decimal:
    return _paid(x.deposit_invoice) + _paid(x.balance_invoice)


def invoice_paid(ctx: Context, source: str) -> None:
    raw, _, part = source.partition(":")
    x = store().bookings.locked(as_uuid(raw, "booking") or UUID(int=0))
    if x is None or x.status not in (e.HELD, e.CONFIRMED):
        return
    if part == "deposit" and x.status == e.HELD:
        x.status, x.confirmed_at, x.hold_until = e.CONFIRMED, now(), None
        store().bookings.save(x)
        _tell(ctx, x)
    if paid(x) >= x.total:
        x.status = e.PAID
        store().bookings.save(x)
        _tell(ctx, x)
    ctx.changed("tours.booking", resource=x.id)


def _call_off(ctx: Context, x: e.Booking, reason: str, refund_pct: int) -> None:
    """Void what's unpaid, send back ``refund_pct`` of what was paid where payments can, and cancel it."""
    back = rules.share(paid(x), refund_pct)
    sent = ZERO
    for invoice in (x.deposit_invoice, x.balance_invoice):
        if invoice is None:
            continue
        if _paid(invoice) == 0:
            billing.void(ctx, invoice, reason or "Booking cancelled")
            continue
        can = billing.refundable(ctx, invoice)
        if can > 0 and sent < back:
            billing.refund(ctx, invoice, min(can, back - sent), f"{x.reference} cancelled")
            sent += min(can, back - sent)
    x.refunded = back
    x.status, x.cancel_reason, x.cancelled_at = e.CANCELLED, reason, now()
    if sent < back:
        x.cancel_reason = f"{reason} (give back {back - sent} by hand)".strip()[:500]
    store().bookings.save(x)


def cancel(ctx: Context, key: Any, reason: str, *, person: UUID | None = None) -> e.Booking:
    """A traveller cancels by the policy they booked under; the place cancels with everything paid sent back."""
    x = booking(ctx, key, lock=True, person=person)
    if x.status not in e.TAKES_SEATS:
        raise Refused("tour_booking_not_open")
    d = store().departures.get(x.departure_id)
    pct = 100
    if person is not None:
        pct = rules.refund_percent(x.policy, (d.starts_on - today(ctx)).days) if x.policy else 0
    _call_off(ctx, x, rules.text(reason, "reason", 300), pct)
    if person is None:
        _tell(ctx, x, x.cancel_reason)
    ctx.changed("tours.booking", resource=x.id)
    return x


def expire(ctx: Context, key: Any) -> str:
    x = store().bookings.locked(as_uuid(key, "booking") or UUID(int=0))
    if x is None or x.status != e.HELD or (x.hold_until and x.hold_until > now()):
        return "kept"
    _call_off(ctx, x, "The deposit wasn't paid in time", 100)
    _tell(ctx, x, x.cancel_reason)
    return "given_up"


def cancel_departure(ctx: Context, key: Any, reason: str) -> e.Departure:
    d = touring.departure(ctx, key, lock=True)
    if d.status != e.SCHEDULED:
        raise Refused("departure_not_scheduled")
    why = rules.text(reason, "reason", 300, needed=True)
    people = []
    for x in store().bookings.of_departure(d.id):
        if x.status in e.TAKES_SEATS:
            _call_off(ctx, store().bookings.locked(x.id), why, 100)
            people.append(x.person_id)
    d.status = e.CANCELLED
    store().departures.save(d)
    t = store().tours.get(d.tour_id)
    ctx.emit(DepartureCancelled(departure=d.id, container=d.container_id, tour_title=t.title if t else "",
                                starts_on=str(d.starts_on), people=sorted(set(people), key=str)))
    ctx.changed("tours.departure", resource=d.id)
    return d


def complete_departure(ctx: Context, key: Any) -> e.Departure:
    d = touring.departure(ctx, key, lock=True)
    if d.status != e.SCHEDULED:
        raise Refused("departure_not_scheduled")
    if d.starts_on > today(ctx):
        raise Refused("departure_not_started")
    for x in store().bookings.of_departure(d.id):
        if x.status in (e.CONFIRMED, e.PAID):
            x.status = e.COMPLETED
            store().bookings.save(x)
    d.status = e.DONE
    store().departures.save(d)
    ctx.changed("tours.departure", resource=d.id)
    return d


def travelling(d: e.Departure) -> list[e.Booking]:
    return [x for x in store().bookings.of_departure(d.id) if x.status in (e.CONFIRMED, e.PAID)]
