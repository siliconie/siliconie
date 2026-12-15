"""Booking space on a freight departure, and the carrier's side: confirming, rejecting and moving it on. Space
is held on the departure from the request until the booking is rejected or cancelled. Once the cargo is
loaded, the shipper owes the carrier its charge (settlement)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.schedules.interface import api as schedules
from siliconie.settlement.interface import api as settlement

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import BOOKING, as_uuid, now, refusals, store

CHARGE = "freight.charge"


def get(booking_id: Any) -> e.Booking:
    try:
        found = store().bookings.get(as_uuid(booking_id))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="booking_not_found")
    return found


def of_shipper(ctx: Context, booking_id: Any) -> e.Booking:
    found = get(booking_id)
    if found.shipper_id != ctx.container.id:
        raise NotFound(code="booking_not_found")
    return found


def of_carrier(ctx: Context, booking_id: Any, *, locked: bool = False) -> e.Booking:
    found = get(booking_id)
    if found.container_id != ctx.container.id:
        raise NotFound(code="booking_not_found")
    return store().bookings.locked(found.id) if locked else found


def _step(b: e.Booking, status: str, note: str = "") -> None:
    b.status = status
    b.steps = [*b.steps, {"status": status, "at": now().isoformat(), "note": note}]


def _told(ctx: Context, b: e.Booking) -> None:
    ctx.emit(ev.BookingChanged(booking=b.id, carrier=b.container_id, shipper=b.shipper_id, status=b.status,
                               bill_number=b.bill_number))


def request(ctx: Context, given: dict[str, Any]) -> e.Booking:
    """The place asks for space on a freight departure: a public one, or one of its own."""
    trip = schedules.departure(given.get("departure"))
    if trip is None:
        raise NotFound(code="departure_not_found")
    kind = rules.mode(trip["service"])
    if kind is None:
        raise Invalid(fields={"departure": "not_a_freight_departure"})
    if not trip["public"] and trip["place"] != ctx.container.id:
        raise NotFound(code="departure_not_found")
    with refusals():
        kg, m3, pieces = rules.cargo(given.get("kg"), given.get("m3"), given.get("pieces") or 0)
        b = e.Booking(
            id=new_id(), container_id=trip["place"], shipper_id=ctx.container.id, departure_id=trip["id"],
            mode=kind, reference=rules.text(given.get("reference"), "reference", 60),
            description=rules.text(given.get("description"), "description", 500, required=True), kg=kg, m3=m3,
            pieces=pieces, dangerous=bool(given.get("dangerous")), value=rules.amount(given.get("value"), "value"),
            currency=(rules.text(given.get("currency"), "currency", 3) or "TZS").upper(),
            consignee_name=rules.text(given.get("consignee_name"), "consignee_name", 120),
            consignee_phone=rules.text(given.get("consignee_phone"), "consignee_phone", 30),
            origin=trip["origin"], destination=trip["destination"], departs_at=trip["departs_at"],
            note=rules.text(given.get("note"), "note", 500), created_at=now())
    space = {k: v for k, v in (("kg", kg), ("m3", m3)) if v}
    b.hold_id = schedules.hold(b.departure_id, space, BOOKING, b.id)["id"]
    _step(b, e.REQUESTED)
    store().bookings.add(b)
    _told(ctx, b)
    return b


def cancel(ctx: Context, booking_id: Any, reason: str = "") -> e.Booking:
    """The shipper calls it off before it is loaded; the space goes back."""
    b = of_shipper(ctx, booking_id)
    b = store().bookings.locked(b.id)
    if b.status not in e.OPEN:
        raise Conflict(code="booking_closed")
    return _close(ctx, b, e.CANCELLED, reason)


def _close(ctx: Context, b: e.Booking, status: str, reason: str) -> e.Booking:
    with refusals():
        note = rules.text(reason, "reason", 300)
    if b.hold_id:
        schedules.release(b.hold_id)
        b.hold_id = None
    _step(b, status, note)
    store().bookings.save(b)
    _told(ctx, b)
    return b


def confirm(ctx: Context, booking_id: Any, charge: Any, currency: str = "") -> e.Booking:
    """The carrier takes it, with its charge; the booking gets its bill number."""
    b = of_carrier(ctx, booking_id, locked=True)
    if b.status != e.REQUESTED:
        raise Conflict(code="booking_closed")
    with refusals():
        b.charge = rules.amount(charge, "charge")
        if currency:
            b.currency = rules.text(currency, "currency", 3).upper()
    b.bill_number = rules.bill_number(b.mode)
    _step(b, e.CONFIRMED)
    store().bookings.save(b)
    _told(ctx, b)
    return b


def reject(ctx: Context, booking_id: Any, reason: str) -> e.Booking:
    b = of_carrier(ctx, booking_id, locked=True)
    if b.status not in e.OPEN:
        raise Conflict(code="booking_closed")
    if not reason.strip():
        raise Invalid(fields={"reason": "required"})
    return _close(ctx, b, e.REJECTED, reason)


def move(ctx: Context, booking_id: Any, status: str, note: str = "") -> e.Booking:
    """The carrier says the cargo was loaded, left, arrived or was released, in that order."""
    b = of_carrier(ctx, booking_id, locked=True)
    if not rules.can_move(b, status):
        raise Conflict(code="booking_closed")
    with refusals():
        _step(b, status, rules.text(note, "note", 300))
    if status == e.LOADED:
        b.hold_id = None  # the space is used, not given back
    store().bookings.save(b)
    if status == e.LOADED and b.charge:
        settlement.owe(b.shipper_id, b.container_id, b.charge, b.currency, CHARGE, source_type=BOOKING,
                       source_id=b.id, memo=f"Freight {b.bill_number}")
    _told(ctx, b)
    return b


def track(bill_number: str) -> e.Booking:
    found = store().bookings.by_bill(str(bill_number or "").strip().upper()[:20])
    if found is None:
        raise NotFound(code="booking_not_found")
    return found


def listed(place: UUID, side: str, status: str, after: UUID | None, limit: int) -> list[e.Booking]:
    if side == "shipper":
        return store().bookings.of_shipper(place, status, after, limit)
    return store().bookings.of_carrier(place, status, after, limit)
