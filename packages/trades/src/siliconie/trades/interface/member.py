"""Trades (``member``): the buyer orders, says what arrived, disputes it, and sees their trades anywhere."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import dealing
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
BUY = "trades.buy"
PERMISSIONS = [BUY]


@dataclass
class Nothing:
    pass


@query("trades.mine", permission=BUY, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.trade(x) for x in store().trades.to(ctx.actor.id)]}


@dataclass
class Order:
    id: UUID
    po_number: str = ""


@command("trades.order", permission=BUY, audiences=MEMBER)
def order(ctx: Context, data: Order) -> dict[str, Any]:
    with refusals():
        return shapes.trade(dealing.order(ctx, data.id, data.po_number))


@dataclass
class Receive:
    id: UUID
    received: dict[str, Any] | None = None  # {"net_weight": "24.6 t", "short": "0.2 t"}
    note: str = ""


@command("trades.receive", permission=BUY, audiences=MEMBER)
def receive(ctx: Context, data: Receive) -> dict[str, Any]:
    """Say the goods arrived, with anything short or wrong."""
    with refusals():
        return shapes.trade(dealing.deliver(ctx, data.id, data.received, data.note))


@dataclass
class Dispute:
    id: UUID
    note: str


@command("trades.dispute", permission=BUY, audiences=MEMBER)
def dispute(ctx: Context, data: Dispute) -> dict[str, Any]:
    with refusals():
        return shapes.trade(dealing.dispute(ctx, data.id, data.note))


@dataclass
class Reason:
    id: UUID
    reason: str


@command("trades.cancel", permission=BUY, audiences=MEMBER)
def cancel(ctx: Context, data: Reason) -> dict[str, Any]:
    """Before the seller confirms."""
    with refusals():
        return shapes.trade(dealing.cancel(ctx, data.id, data.reason, buyer=True))


OPERATIONS = [mine, order, receive, dispute, cancel]
