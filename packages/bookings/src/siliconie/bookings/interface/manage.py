"""Bookings, for the people who run a place (``manage``): the services on offer, the resources that deliver them
and their hours, time away, and the diary: booking for someone, approving, moving, cancelling, and marking each
booking done or a no-show."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import booking, setup
from ..application.ports import refusals, store
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, DIARY = "bookings.read", "bookings.manage", "bookings.diary"
PERMISSIONS = [READ, WRITE, DIARY]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


def day(value: str, name: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


@dataclass
class Listing:
    status: str = ""


@query("bookings.service.list", permission=READ, audiences=MANAGE)
def service_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.service(s) for s in store().services.of(ctx.container.id, status=data.status)]}


@dataclass
class ServiceSet:
    id: UUID | None = None  # none: a new service
    name: str | None = None
    summary: str | None = None
    minutes: int | None = None
    buffer_minutes: int | None = None
    capacity: int | None = None
    price: str | None = None
    deposit: str | None = None
    currency: str | None = None
    needs_approval: bool | None = None
    open_to: str | None = None  # members or anyone
    lead_minutes: int | None = None
    horizon_days: int | None = None
    cancel_hours: int | None = None
    resources: list[str] | None = None
    status: str | None = None  # active or archived


@command("bookings.service.set", permission=WRITE, audiences=MANAGE)
def service_set(ctx: Context, data: ServiceSet) -> dict[str, Any]:
    with refusals():
        return shapes.service(setup.set_service(ctx, data.id, given_of(data)))


@query("bookings.resource.list", permission=READ, audiences=MANAGE)
def resource_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.resource(r) for r in store().resources.of(ctx.container.id, status=data.status)]}


@dataclass
class ResourceSet:
    id: UUID | None = None
    name: str | None = None
    kind: str | None = None  # person, room or thing
    person: UUID | None = None
    time_zone: str | None = None
    hours: list[dict[str, Any]] | None = None
    status: str | None = None


@command("bookings.resource.set", permission=WRITE, audiences=MANAGE)
def resource_set(ctx: Context, data: ResourceSet) -> dict[str, Any]:
    with refusals():
        return shapes.resource(setup.set_resource(ctx, data.id, given_of(data)))


@dataclass
class Away:
    resource: UUID
    starts_at: datetime
    ends_at: datetime
    reason: str = ""


@command("bookings.block.add", permission=WRITE, audiences=MANAGE)
def block_add(ctx: Context, data: Away) -> dict[str, Any]:
    with refusals():
        return shapes.block(setup.block(ctx, data.resource, data.starts_at, data.ends_at, data.reason))


@dataclass
class One:
    id: UUID


@command("bookings.block.remove", permission=WRITE, audiences=MANAGE)
def block_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        setup.unblock(ctx, data.id)
    return {"removed": True}


@dataclass
class Span:
    resource: UUID
    since: datetime
    until: datetime


@query("bookings.block.list", permission=READ, audiences=MANAGE)
def block_list(ctx: Context, data: Span) -> dict[str, Any]:
    with refusals():
        r = setup.resource(ctx, data.resource)
    return {"items": [shapes.block(b) for b in store().blocks.of(r.id, data.since, data.until)]}


@dataclass
class Find:
    service: UUID
    since: str  # the first day, such as 2026-12-28
    until: str = ""  # the last day; empty: the same day
    resource: UUID | None = None


@query("bookings.slots", permission=READ, audiences=MANAGE)
def slots(ctx: Context, data: Find) -> dict[str, Any]:
    """Open slots, as staff see them: from now, with no limit on how far ahead."""
    with refusals():
        first = day(data.since, "since")
        return {"items": booking.slots(ctx, setup.service(ctx, data.service), first,
                                       day(data.until, "until") if data.until else first, resource=data.resource,
                                       staff=True)}


@dataclass
class Diary:
    since: datetime | None = None
    until: datetime | None = None
    status: str = ""
    resource: UUID | None = None


@query("bookings.booking.list", permission=READ, audiences=MANAGE)
def booking_list(ctx: Context, data: Diary) -> dict[str, Any]:
    return {"items": [shapes.booking(b, staff=True) for b in
                      store().bookings.of(ctx.container.id, data.since, data.until, status=data.status,
                                          resource=data.resource)]}


@query("bookings.booking.show", permission=READ, audiences=MANAGE)
def booking_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.get(ctx, data.id), staff=True)


@dataclass
class Make:
    service: UUID
    starts_at: datetime
    resource: UUID | None = None
    seats: int = 1
    person: UUID | None = None  # someone with an account; or give a name
    name: str = ""
    phone: str = ""
    note: str = ""


@command("bookings.booking.make", permission=DIARY, audiences=MANAGE)
def booking_make(ctx: Context, data: Make) -> dict[str, Any]:
    """Book for someone: at the desk or on the phone. Nothing is paid up front and it needs no approval."""
    with refusals():
        b, _ = booking.book(ctx, data.service, given_of(data), staff=True)
    return shapes.booking(b, staff=True)


@command("bookings.booking.approve", permission=DIARY, audiences=MANAGE)
def booking_approve(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.approve(ctx, data.id), staff=True)


@dataclass
class WithNote:
    id: UUID
    note: str = ""


@command("bookings.booking.decline", permission=DIARY, audiences=MANAGE)
def booking_decline(ctx: Context, data: WithNote) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.decline(ctx, data.id, data.note), staff=True)


@command("bookings.booking.cancel", permission=DIARY, audiences=MANAGE)
def booking_cancel(ctx: Context, data: WithNote) -> dict[str, Any]:
    """Cancel a booking. A deposit paid is given back."""
    with refusals():
        return shapes.booking(booking.cancel(ctx, data.id, own=False, note=data.note), staff=True)


@dataclass
class Move:
    id: UUID
    starts_at: datetime
    resource: UUID | None = None


@command("bookings.booking.move", permission=DIARY, audiences=MANAGE)
def booking_move(ctx: Context, data: Move) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.move(ctx, data.id, data.starts_at, data.resource, own=False), staff=True)


@command("bookings.booking.done", permission=DIARY, audiences=MANAGE)
def booking_done(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.mark(ctx, data.id, no_show=False), staff=True)


@command("bookings.booking.no_show", permission=DIARY, audiences=MANAGE)
def booking_no_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.mark(ctx, data.id, no_show=True), staff=True)


OPERATIONS = [service_list, service_set, resource_list, resource_set, block_add, block_remove, block_list, slots,
              booking_list, booking_show, booking_make, booking_approve, booking_decline, booking_cancel,
              booking_move, booking_done, booking_no_show]
