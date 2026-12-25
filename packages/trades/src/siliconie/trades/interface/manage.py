"""Trades (``manage``): the seller writes down an agreed deal and moves it through its stages."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import dealing
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "trades.read", "trades.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Agree:
    person: UUID  # the buyer
    title: str
    quantity: str
    unit_price: str
    unit: str = ""  # from the lot when there is one
    currency: str = ""
    lot: UUID | None = None  # where the goods come from
    deposit_percent: int = 0
    incoterm: str = "EXW"
    delivery_place: str = ""
    delivery_by: str | None = None
    terms: str = ""


@command("trades.trade.create", permission=WRITE, audiences=MANAGE)
def create(ctx: Context, data: Agree) -> dict[str, Any]:
    """Write down a deal agreed with a buyer; they're told, and order it."""
    with refusals():
        return shapes.trade(dealing.create(ctx, vars(data)))


@dataclass
class FromQuote:
    quote: UUID  # an accepted quote
    quantity: str | None = None  # from the quote's one line, if it has one
    unit: str = ""
    lot: UUID | None = None
    incoterm: str = "EXW"
    delivery_place: str = ""
    delivery_by: str | None = None


@command("trades.trade.from_quote", permission=WRITE, audiences=MANAGE)
def from_quote(ctx: Context, data: FromQuote) -> dict[str, Any]:
    """Carry an accepted quote on as a trade, already confirmed, using the quote's invoices."""
    with refusals():
        return shapes.trade(dealing.from_quote(ctx, vars(data)))


@dataclass
class Filter:
    stage: str = ""


@query("trades.trade.list", permission=READ, audiences=MANAGE)
def trade_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return {"items": [shapes.trade(x) for x in store().trades.of(ctx.container.id, data.stage)]}


@dataclass
class One:
    id: UUID


@query("trades.trade.show", permission=READ, audiences=MANAGE)
def show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.trade(dealing.trade(ctx, data.id))


@command("trades.trade.confirm", permission=WRITE, audiences=MANAGE)
def confirm(ctx: Context, data: One) -> dict[str, Any]:
    """Confirm an order: the deposit and the rest are billed."""
    with refusals():
        return shapes.trade(dealing.confirm(ctx, data.id))


@dataclass
class Note:
    id: UUID
    note: str = ""


@command("trades.trade.prepare", permission=WRITE, audiences=MANAGE)
def prepare(ctx: Context, data: Note) -> dict[str, Any]:
    with refusals():
        return shapes.trade(dealing.prepare(ctx, data.id, data.note))


@dataclass
class Inspect:
    id: UUID
    found: dict[str, Any] | None = None  # {"net_weight": "24.8 t", "inspector": "SGS"}
    note: str = ""


@command("trades.trade.inspect", permission=WRITE, audiences=MANAGE)
def inspect(ctx: Context, data: Inspect) -> dict[str, Any]:
    with refusals():
        return shapes.trade(dealing.inspect(ctx, data.id, data.found, data.note))


@dataclass
class Dispatch:
    id: UUID
    shipment: dict[str, Any] | None = None  # {"carrier": "...", "truck": "T 123 ABC", "waybill": "..."}
    note: str = ""


@command("trades.trade.dispatch", permission=WRITE, audiences=MANAGE)
def dispatch(ctx: Context, data: Dispatch) -> dict[str, Any]:
    """Hand the goods to the carrier; they leave the lot they came from."""
    with refusals():
        return shapes.trade(dealing.dispatch(ctx, data.id, data.shipment, data.note))


@command("trades.trade.resolve", permission=WRITE, audiences=MANAGE)
def resolve(ctx: Context, data: Note) -> dict[str, Any]:
    """Say how a dispute was settled."""
    with refusals():
        return shapes.trade(dealing.resolve(ctx, data.id, data.note))


@command("trades.trade.close", permission=WRITE, audiences=MANAGE)
def close(ctx: Context, data: Note) -> dict[str, Any]:
    with refusals():
        return shapes.trade(dealing.close(ctx, data.id, data.note))


@dataclass
class Reason:
    id: UUID
    reason: str


@command("trades.trade.cancel", permission=WRITE, audiences=MANAGE)
def cancel(ctx: Context, data: Reason) -> dict[str, Any]:
    """Before dispatch: unpaid invoices called off, what was paid sent back."""
    with refusals():
        return shapes.trade(dealing.cancel(ctx, data.id, data.reason))


OPERATIONS = [create, from_quote, trade_list, show, confirm, prepare, inspect, dispatch, resolve, close, cancel]
