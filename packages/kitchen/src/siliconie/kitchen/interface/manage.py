"""Kitchen (``manage``): taking orders, moving them through the kitchen, paying, the open board and the day."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import orders
from ..application.ports import now, refusals, zone
from ..domain import entities as e

MANAGE = ["manage"]
READ, TAKE, COOK, FIGURES = "kitchen.read", "kitchen.take", "kitchen.cook", "kitchen.figures"
PERMISSIONS = [READ, TAKE, COOK, FIGURES]


def shape(x: e.Order) -> dict[str, Any]:
    return {"id": x.id, "number": x.number, "channel": x.channel, "label": x.label, "status": x.status,
            "note": x.note, "lines": x.lines, "total": x.total, "paid": x.paid, "method": x.method,
            "reference": x.reference, "taken_by": x.taken_by, "created_at": x.created_at, "ready_at": x.ready_at,
            "served_at": x.served_at, "cancel_reason": x.cancel_reason}


@dataclass
class Take:
    lines: list[dict[str, Any]]  # [{"recipe", "quantity", "note"}]
    channel: str = "dine_in"  # dine_in, takeaway or delivery
    label: str = ""  # a table, a name
    note: str = ""
    reference: str = ""  # the till's own; the same again answers the first order


@command("kitchen.order.take", permission=TAKE, audiences=MANAGE)
def take(ctx: Context, data: Take) -> dict[str, Any]:
    with refusals():
        return shape(orders.take(ctx, vars(data)))


@dataclass
class Move:
    id: UUID
    to: str  # preparing, ready, served or cancelled
    reason: str = ""


@command("kitchen.order.move", permission=COOK, audiences=MANAGE)
def move(ctx: Context, data: Move) -> dict[str, Any]:
    with refusals():
        return shape(orders.move(ctx, data.id, data.to, data.reason))


@dataclass
class Pay:
    id: UUID
    method: str = "cash"  # cash, mobile_money, card or other


@command("kitchen.order.pay", permission=TAKE, audiences=MANAGE)
def pay(ctx: Context, data: Pay) -> dict[str, Any]:
    with refusals():
        return shape(orders.pay(ctx, data.id, data.method))


@dataclass
class Nothing:
    pass


@query("kitchen.board", permission=READ, audiences=MANAGE)
def board(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Every order not yet served or cancelled, oldest first, by status: the kitchen's screen."""
    found = orders.store().orders.of(ctx.container.id, statuses=e.OPEN)
    return {status: [shape(x) for x in found if x.status == status] for status in e.OPEN}


@dataclass
class Day:
    day: date | None = None  # none: today


@query("kitchen.order.list", permission=READ, audiences=MANAGE)
def order_list(ctx: Context, data: Day) -> dict[str, Any]:
    day = data.day or now().astimezone(zone(ctx)).date()
    return {"items": [shape(x) for x in orders.day_orders(ctx, day)]}


@query("kitchen.summary", permission=FIGURES, audiences=MANAGE)
def summary(ctx: Context, data: Day) -> dict[str, Any]:
    """A day's orders, takings, what the food cost, the margin, the busiest dishes and how long orders take."""
    return orders.summary(ctx, data.day or now().astimezone(zone(ctx)).date())


OPERATIONS = [take, move, pay, board, order_list, summary]
