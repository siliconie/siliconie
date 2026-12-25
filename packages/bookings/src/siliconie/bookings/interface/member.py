"""Booking (``member``): the services on offer, their open slots, booking one, and one's own bookings."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, command, query

from ..application import booking
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes
from .manage import day

MEMBER = ["member"]
BOOK = "bookings.book"
PERMISSIONS = [BOOK]


@dataclass
class Nothing:
    pass


@query("bookings.services", permission=BOOK, audiences=MEMBER)
def services(ctx: Context, data: Nothing) -> dict[str, Any]:
    member = containers.is_member(ctx.actor.id, ctx.container.id, through_ancestors=True)
    return {"items": [shapes.offered(s) for s in store().services.of(ctx.container.id, status=e.ACTIVE)
                      if member or s.open_to == e.ANYONE]}


@dataclass
class Find:
    service: UUID
    since: str  # the first day, such as 2026-12-28
    until: str = ""
    resource: UUID | None = None


@query("bookings.slots.find", permission=BOOK, audiences=MEMBER)
def find(ctx: Context, data: Find) -> dict[str, Any]:
    with refusals():
        first = day(data.since, "since")
        return {"items": booking.slots(ctx, booking.offered(ctx, data.service), first,
                                       day(data.until, "until") if data.until else first, resource=data.resource)}


@dataclass
class Book:
    service: UUID
    starts_at: datetime
    resource: UUID | None = None  # none: whoever is free
    seats: int = 1
    note: str = ""
    account: str | None = None  # for a deposit: the number or card holder paying
    method: str | None = None
    network: str | None = None
    payer: dict[str, str] | None = None
    return_url: str | None = None


@command("bookings.book", permission=BOOK, audiences=MEMBER)
def book(ctx: Context, data: Book) -> dict[str, Any]:
    """Book a slot. Where the service asks for a deposit it is paid now; the booking is held for half an hour
    while the payment comes through."""
    with refusals():
        b, next_url = booking.book(ctx, data.service, {
            "starts_at": data.starts_at, "resource": data.resource, "seats": data.seats, "note": data.note,
            "pay": {"account": data.account, "method": data.method, "network": data.network, "payer": data.payer,
                    "return_url": data.return_url}})
    return {**shapes.booking(b), "next_url": next_url}


@query("bookings.mine", permission=BOOK, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.booking(b) for b in store().bookings.of_person(ctx.container.id, ctx.actor.id)]}


@dataclass
class One:
    id: UUID


@command("bookings.cancel", permission=BOOK, audiences=MEMBER)
def cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Cancel one's own booking. In good time the deposit comes back; late, the place keeps it."""
    with refusals():
        return shapes.booking(booking.cancel(ctx, data.id, own=True))


@dataclass
class Move:
    id: UUID
    starts_at: datetime
    resource: UUID | None = None


@command("bookings.move", permission=BOOK, audiences=MEMBER)
def move(ctx: Context, data: Move) -> dict[str, Any]:
    with refusals():
        return shapes.booking(booking.move(ctx, data.id, data.starts_at, data.resource, own=True))


OPERATIONS = [services, find, book, mine, cancel, move]
