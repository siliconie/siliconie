"""Running events in a place (``manage``): plan them with their tickets, publish, change or call them off, see
and manage who registered and who came."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import booking, planning
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "events.read", "events.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Listing(Page):
    status: str = ""
    upcoming: bool = False


@query("events.event.list", permission=READ, audiences=MANAGE)
def event_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's events, newest first."""
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_event_status")
    out = page_of(ctx, lambda after, limit: store().events.page(
        ctx.container.id, after, limit, statuses=[data.status] if data.status else [], upcoming=data.upcoming),
        data, lambda ev: ev)
    return {**out, "items": shapes.events(out["items"], staff=True)}


@dataclass
class One:
    id: UUID


@query("events.event.show", permission=READ, audiences=MANAGE)
def event_show(ctx: Context, data: One) -> dict[str, Any]:
    """An event with its tickets, seats taken and money, and who came."""
    with refusals():
        return shapes.event(planning.get(ctx, data.id), staff=True)


@dataclass
class Ticket:
    name: str = ""
    price: Decimal = Decimal("0")
    currency: str = ""
    quantity: int | None = None
    per_order: int | None = None
    sales_start: datetime | None = None
    sales_end: datetime | None = None
    description: str = ""
    on_sale: bool | None = None


@dataclass
class Create:
    title: str
    description: str = ""
    kind: str = ""
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str = ""
    online_url: str = ""
    capacity: int | None = None
    visibility: str = e.PLACE
    tickets: list[dict[str, Any]] = field(default_factory=list)  # Ticket's fields; one free ticket at least


@command("events.event.create", permission=WRITE, audiences=MANAGE)
def event_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Draft an event. It opens for registration with ``events.event.publish``."""
    with refusals():
        return shapes.event(planning.create(ctx, vars(data)), staff=True)


@dataclass
class Update:
    id: UUID
    title: str | None = None
    description: str | None = None
    kind: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str | None = None
    online_url: str | None = None
    capacity: int | None = None
    visibility: str | None = None


@command("events.event.update", permission=WRITE, audiences=MANAGE)
def event_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change an event. Once published, people holding seats hear of a new time or place."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        return shapes.event(planning.update(ctx, data.id, given), staff=True)


@command("events.event.publish", permission=WRITE, audiences=MANAGE)
def event_publish(ctx: Context, data: One) -> dict[str, Any]:
    """Open it for registration: it needs a start, a venue or link, and a ticket."""
    with refusals():
        return shapes.event(planning.publish(ctx, data.id), staff=True)


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("events.event.cancel", permission=WRITE, audiences=MANAGE)
def event_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Call it off, saying why: every seat is cancelled, passes stop working, paid seats are refunded where they
    can be, and people are told."""
    with refusals():
        ev, n = planning.cancel(ctx, data.id, data.reason)
    return {**shapes.event(ev, staff=True), "cancelled_registrations": n}


@dataclass
class AddTicket(Ticket):
    event: UUID | None = None


@command("events.ticket.add", permission=WRITE, audiences=MANAGE)
def ticket_add(ctx: Context, data: AddTicket) -> dict[str, Any]:
    """Add a kind of ticket: free or priced, with seats and a sales window."""
    given = {k: v for k, v in vars(data).items() if k != "event" and v not in (None, "")}
    given.setdefault("price", data.price)
    with refusals():
        t = planning.add_ticket(ctx, data.event, given)
        return shapes.ticket(planning.get(ctx, data.event), t)


@dataclass
class UpdateTicket:
    id: UUID
    name: str | None = None
    price: Decimal | None = None
    currency: str | None = None
    quantity: int | None = None
    per_order: int | None = None
    sales_start: datetime | None = None
    sales_end: datetime | None = None
    description: str | None = None
    on_sale: bool | None = None


@command("events.ticket.update", permission=WRITE, audiences=MANAGE)
def ticket_update(ctx: Context, data: UpdateTicket) -> dict[str, Any]:
    """Change a kind of ticket. Its price can't change once people hold it; take it off sale instead."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        t = planning.update_ticket(ctx, data.id, given)
        return shapes.ticket(store().events.get(t.event_id), t)


@command("events.ticket.remove", permission=WRITE, audiences=MANAGE)
def ticket_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Remove a kind of ticket nobody has registered for."""
    with refusals():
        planning.remove_ticket(ctx, data.id)
    return {"removed": True}


@dataclass
class Registrations(Page):
    event: UUID | None = None
    status: str = ""


@query("events.registration.list", permission=READ, audiences=MANAGE)
def registration_list(ctx: Context, data: Registrations) -> dict[str, Any]:
    """Who registered for an event, newest first."""
    with refusals():
        ev = planning.get(ctx, data.event)
        if data.status and data.status not in e.REG_STATUSES:
            raise Rejected("status", "invalid_registration_status")
    out = page_of(ctx, lambda after, limit: store().registrations.page(
        ev.id, after, limit, statuses=[data.status] if data.status else []), data, lambda r: r)
    return {**out, "items": shapes.registrations(out["items"])}


@dataclass
class Add:
    ticket: UUID
    seats: int = 1
    person: UUID | None = None
    name: str = ""  # who it is for, without an account


@command("events.registration.add", permission=WRITE, audiences=MANAGE)
def registration_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Register someone by hand (a guest, a speaker, a seat paid in cash): confirmed at once, with passes."""
    with refusals():
        r, _ = booking.register(ctx, data.ticket, data.seats, person=data.person, name=data.name, by_staff=True)
    return shapes.registrations([r], codes=True)[0]


@dataclass
class CancelOne:
    id: UUID
    reason: str = ""
    refund: bool = True


@command("events.registration.cancel", permission=WRITE, audiences=MANAGE)
def registration_cancel(ctx: Context, data: CancelOne) -> dict[str, Any]:
    """Cancel someone's seats: their passes stop working, and a paid seat is refunded where it can be."""
    with refusals():
        r = booking.get(ctx, data.id, lock=True)
        booking.withdraw(ctx, r, note=data.reason, refund=data.refund)
    return shapes.registrations([r])[0]


OPERATIONS = [event_list, event_show, event_create, event_update, event_publish, event_cancel, ticket_add,
              ticket_update, ticket_remove, registration_list, registration_add, registration_cancel]
