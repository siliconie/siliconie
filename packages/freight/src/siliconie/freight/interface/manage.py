"""Freight for a place's staff. As a shipper (``freight.book``): book space on a freight departure, see and
cancel bookings. As a carrier (``freight.operate``): see bookings received, confirm or reject them, and record
the cargo loaded, departed, arrived and released."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import bookings
from . import shapes

MANAGE = ["manage"]
BOOK = "freight.book"
OPERATE = "freight.operate"
PERMISSIONS = [BOOK, OPERATE]
PLACES = ("carrier", "shipper")  # the places named beside their ids in each answer


@dataclass
class Request:
    departure: UUID
    description: str
    kg: str = "0"
    m3: str = "0"
    pieces: int = 0
    dangerous: bool = False
    value: str = "0"
    currency: str = "TZS"
    consignee_name: str = ""
    consignee_phone: str = ""
    reference: str = ""
    note: str = ""


@command("freight.booking.request", permission=BOOK, audiences=MANAGE)
def booking_request(ctx: Context, data: Request) -> dict[str, Any]:
    """Book space on a freight departure (found with ``schedules.departure.search``); its weight and volume are
    held for you until the carrier answers."""
    found = shapes.booking(bookings.request(ctx, vars(data)))
    return shapes.named(found, *PLACES)


@dataclass
class Listing(Page):
    status: str = ""


@query("freight.booking.list", permission=BOOK, audiences=MANAGE)
def booking_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's bookings, newest first."""
    found = page_of(ctx, lambda after, limit: bookings.listed(ctx.container.id, "shipper", data.status, after, limit),
                    data, shapes.booking)
    return shapes.named(found, *PLACES)


@dataclass
class One:
    id: UUID


@query("freight.booking.show", permission=BOOK, audiences=MANAGE)
def booking_show(ctx: Context, data: One) -> dict[str, Any]:
    found = shapes.booking(bookings.of_shipper(ctx, data.id))
    return shapes.named(found, *PLACES)


@dataclass
class Reason:
    id: UUID
    reason: str = ""


@command("freight.booking.cancel", permission=BOOK, audiences=MANAGE)
def booking_cancel(ctx: Context, data: Reason) -> dict[str, Any]:
    """Call a booking off before it is loaded."""
    found = shapes.booking(bookings.cancel(ctx, data.id, data.reason))
    return shapes.named(found, *PLACES)


@query("freight.booking.received", permission=OPERATE, audiences=MANAGE)
def booking_received(ctx: Context, data: Listing) -> dict[str, Any]:
    """Bookings on the place's departures, newest first."""
    found = page_of(ctx, lambda after, limit: bookings.listed(ctx.container.id, "carrier", data.status, after, limit),
                    data, shapes.booking)
    return shapes.named(found, *PLACES)


@dataclass
class Confirm:
    id: UUID
    charge: str = "0"
    currency: str = ""


@command("freight.booking.confirm", permission=OPERATE, audiences=MANAGE)
def booking_confirm(ctx: Context, data: Confirm) -> dict[str, Any]:
    """Take a booking, with its charge: it gets its bill number (a bill of lading or air waybill)."""
    found = shapes.booking(bookings.confirm(ctx, data.id, data.charge, data.currency))
    return shapes.named(found, *PLACES)


@command("freight.booking.reject", permission=OPERATE, audiences=MANAGE)
def booking_reject(ctx: Context, data: Reason) -> dict[str, Any]:
    """Turn a booking down saying why; its space goes back."""
    found = shapes.booking(bookings.reject(ctx, data.id, data.reason))
    return shapes.named(found, *PLACES)


@dataclass
class Move:
    id: UUID
    status: str  # loaded, departed, arrived, released
    note: str = ""


@command("freight.booking.record", permission=OPERATE, audiences=MANAGE)
def booking_record(ctx: Context, data: Move) -> dict[str, Any]:
    """Say the cargo was loaded, left, arrived or was released, in that order. Once loaded, the shipper owes the
    charge (settlement)."""
    found = shapes.booking(bookings.move(ctx, data.id, data.status, data.note))
    return shapes.named(found, *PLACES)


OPERATIONS = [booking_request, booking_list, booking_show, booking_cancel, booking_received, booking_confirm,
              booking_reject, booking_record]
