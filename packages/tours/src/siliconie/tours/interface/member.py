"""Tours (``member``): anyone signed in books seats on a departure, sees their bookings and cancels them by the
policy they booked under."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import booking
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
BOOK = "tours.book"
PERMISSIONS = [BOOK]


@dataclass
class Book:
    departure: UUID
    adults: int = 1
    children: int = 0
    contact_name: str = ""
    contact_phone: str = ""
    contact_email: str = ""
    travellers: list[dict[str, Any]] | None = None  # [{"name", "age", "nationality"}]
    requests: str = ""


@command("tours.book", permission=BOOK, audiences=MEMBER)
def book(ctx: Context, data: Book) -> dict[str, Any]:
    """Book seats. Instant tours bill the deposit at once; others wait for the place to accept."""
    with refusals():
        given = {k: getattr(data, k) for k in data.__dataclass_fields__ if k != "departure"}
        return shapes.booked(booking.book(ctx, data.departure, given))


@dataclass
class Nothing:
    pass


@query("tours.mine", permission=BOOK, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.booked(x) for x in store().bookings.of_person(ctx.actor.id)
                      if x.container_id == ctx.container.id]}


@dataclass
class Cancel:
    id: UUID
    reason: str = ""


@command("tours.cancel", permission=BOOK, audiences=MEMBER)
def cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Cancel one's own booking; what comes back follows the policy it was booked under."""
    with refusals():
        return shapes.booked(booking.cancel(ctx, data.id, data.reason, person=ctx.actor.id))


OPERATIONS = [book, mine, cancel]
