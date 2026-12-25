"""Tours (``manage``): the place's staff set up tours and departures, answer requests, see who's travelling, and
cancel or close departures."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import booking, touring
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE, DESK = "tours.read", "tours.manage", "tours.bookings"
PERMISSIONS = [READ, WRITE, DESK]


def _given(data: Any, skip: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in skip and (v := getattr(data, f.name)) is not None}


@dataclass
class Nothing:
    pass


@query("tours.tour.list", permission=READ, audiences=MANAGE)
def tour_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.tour(t) for t in store().tours.of(ctx.container.id)]}


@dataclass
class TourSet:
    id: UUID | None = None  # none: a new tour
    title: str | None = None
    slug: str | None = None
    adult_price: str | None = None
    child_price: str | None = None
    summary: str | None = None
    description: str | None = None
    category: str | None = None  # safari, beach, culture, trek, city, adventure or other
    region: str | None = None
    destinations: list[str] | None = None
    duration_days: int | None = None
    difficulty: str | None = None  # easy, moderate or hard
    min_age: int | None = None
    group_max: int | None = None
    booking_mode: str | None = None  # instant or request
    inclusions: list[str] | None = None
    exclusions: list[str] | None = None
    itinerary: list[dict[str, Any]] | None = None  # [{"day", "title", "description"}]
    deposit_percent: int | None = None
    balance_due_days: int | None = None
    hold_hours: int | None = None
    cancellation: list[dict[str, Any]] | None = None  # [{"days_before", "refund_percent"}]
    status: str | None = None  # draft, published or archived


@command("tours.tour.set", permission=WRITE, audiences=MANAGE)
def tour_set(ctx: Context, data: TourSet) -> dict[str, Any]:
    with refusals():
        return shapes.tour(touring.set_tour(ctx, data.id, _given(data)))


@dataclass
class OfTour:
    tour: UUID


@query("tours.departure.list", permission=READ, audiences=MANAGE)
def departure_list(ctx: Context, data: OfTour) -> dict[str, Any]:
    with refusals():
        t = touring.tour(ctx, data.tour)
    return {"items": [shapes.departure(d, staff=True) for d in store().departures.of(t.id)]}


@dataclass
class DepartureSet:
    id: UUID | None = None  # none: a new departure of ``tour``
    tour: UUID | None = None
    starts_on: date | None = None
    seats: int | None = None
    price: str | None = None  # none: the tour's adult price
    guide: UUID | None = None
    vehicle: str | None = None
    notes: str | None = None


@command("tours.departure.set", permission=WRITE, audiences=MANAGE)
def departure_set(ctx: Context, data: DepartureSet) -> dict[str, Any]:
    with refusals():
        return shapes.departure(touring.set_departure(ctx, data.id, _given(data)), staff=True)


@dataclass
class Reason:
    id: UUID
    reason: str


@command("tours.departure.cancel", permission=WRITE, audiences=MANAGE)
def departure_cancel(ctx: Context, data: Reason) -> dict[str, Any]:
    """Call a departure off: every booking on it is cancelled and what was paid sent back."""
    with refusals():
        return shapes.departure(booking.cancel_departure(ctx, data.id, data.reason), staff=True)


@dataclass
class One:
    id: UUID


@command("tours.departure.complete", permission=DESK, audiences=MANAGE)
def departure_complete(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.departure(booking.complete_departure(ctx, data.id), staff=True)


@query("tours.departure.travellers", permission=DESK, audiences=MANAGE)
def departure_travellers(ctx: Context, data: One) -> dict[str, Any]:
    """Who's going: the confirmed and paid bookings, with their travellers and contacts."""
    with refusals():
        d = touring.departure(ctx, data.id)
    return {"items": [shapes.booked(x, staff=True) for x in booking.travelling(d)]}


@dataclass
class Bookings:
    status: str = ""


@query("tours.booking.list", permission=DESK, audiences=MANAGE)
def booking_list(ctx: Context, data: Bookings) -> dict[str, Any]:
    return {"items": [shapes.booked(x, staff=True) for x in store().bookings.of_place(ctx.container.id,
                                                                                       status=data.status)]}


@dataclass
class Decide:
    id: UUID
    note: str = ""


@command("tours.booking.accept", permission=DESK, audiences=MANAGE)
def booking_accept(ctx: Context, data: Decide) -> dict[str, Any]:
    """Accept a request: the deposit and balance are billed."""
    with refusals():
        return shapes.booked(booking.accept(ctx, data.id, data.note), staff=True)


@command("tours.booking.decline", permission=DESK, audiences=MANAGE)
def booking_decline(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.booked(booking.decline(ctx, data.id, data.note), staff=True)


@command("tours.booking.cancel", permission=DESK, audiences=MANAGE)
def booking_cancel(ctx: Context, data: Reason) -> dict[str, Any]:
    """The place cancels a booking: everything paid is sent back."""
    with refusals():
        return shapes.booked(booking.cancel(ctx, data.id, data.reason), staff=True)


OPERATIONS = [tour_list, tour_set, departure_list, departure_set, departure_cancel, departure_complete,
              departure_travellers, booking_list, booking_accept, booking_decline, booking_cancel]
