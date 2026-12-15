"""The warehouse for a place's staff (``warehouse.operate``): locations, receiving, moving and counting goods,
and dispatching releases. For a client place's staff (``warehouse.store``): its goods in warehouses, and asking
for them to go out."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import releases, stock
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
OPERATE = "warehouse.operate"
STORE = "warehouse.store"
PERMISSIONS = [OPERATE, STORE]
PLACES = ("warehouse", "client")  # the places named beside their ids in each answer


@query("warehouse.location.list", permission=OPERATE, audiences=MANAGE)
def location_list(ctx: Context) -> list[dict[str, Any]]:
    return [shapes.location(x) for x in store().locations.of(ctx.container.id)]


@dataclass
class NewLocation:
    code: str  # such as A-01-3
    kind: str = "rack"  # rack, floor, cold, bonded
    note: str = ""


@command("warehouse.location.create", permission=OPERATE, audiences=MANAGE)
def location_create(ctx: Context, data: NewLocation) -> dict[str, Any]:
    return shapes.location(stock.add_location(ctx.container.id, vars(data)))


@dataclass
class Receive:
    sku: str
    description: str
    quantity: str
    location: UUID
    client: UUID | None = None  # the place the goods belong to; the warehouse itself when empty
    unit: str = ""
    reference: str = ""  # such as a bill number
    declaration: UUID | None = None  # a customs declaration; held in bond until it is cleared
    charge: str = "0"  # handling, owed by the client
    currency: str = "TZS"


@command("warehouse.lot.receive", permission=OPERATE, audiences=MANAGE)
def lot_receive(ctx: Context, data: Receive) -> dict[str, Any]:
    """Goods came in for a client. Goods awaiting customs go in a bonded location and are held there."""
    found = shapes.lot(stock.receive(ctx.container.id, vars(data)))
    return shapes.named(found, *PLACES)


@dataclass
class Move:
    id: UUID
    location: UUID
    quantity: str = ""  # part of the lot; all that is free when empty


@command("warehouse.lot.move", permission=OPERATE, audiences=MANAGE)
def lot_move(ctx: Context, data: Move) -> dict[str, Any]:
    """Move goods to another location; part of a lot becomes its own lot there."""
    found = shapes.lot(stock.move(ctx.container.id, data.id, data.location, data.quantity))
    return shapes.named(found, *PLACES)


@dataclass
class Count:
    id: UUID
    counted: str
    note: str = ""


@command("warehouse.lot.count", permission=OPERATE, audiences=MANAGE)
def lot_count(ctx: Context, data: Count) -> dict[str, Any]:
    """Record what a count found."""
    found = shapes.lot(stock.count(ctx.container.id, data.id, data.counted, data.note))
    return shapes.named(found, *PLACES)


@dataclass
class Lots(Page):
    client: UUID | None = None


@query("warehouse.lot.list", permission=OPERATE, audiences=MANAGE)
def lot_list(ctx: Context, data: Lots) -> dict[str, Any]:
    """Goods in the warehouse, newest first, maybe of one client."""
    found = page_of(ctx, lambda after, limit: store().lots.of_warehouse(ctx.container.id, data.client, after, limit),
                    data, shapes.lot)
    return shapes.named(found, *PLACES)


@dataclass
class One:
    id: UUID


@query("warehouse.lot.show", permission=OPERATE, audiences=MANAGE)
def lot_show(ctx: Context, data: One) -> dict[str, Any]:
    """A lot with every movement it had."""
    found = stock.lot(ctx.container.id, data.id)
    found = {**shapes.lot(found), "movements": [shapes.movement(x) for x in store().movements.of_lot(found.id)]}
    return shapes.named(found, *PLACES)


@dataclass
class Listing(Page):
    status: str = ""


@query("warehouse.release.received", permission=OPERATE, audiences=MANAGE)
def release_received(ctx: Context, data: Listing) -> dict[str, Any]:
    """Releases clients asked of the warehouse, newest first."""
    found = page_of(ctx, lambda after, limit: releases.listed(ctx.container.id, "warehouse", data.status, after,
                                                               limit), data, shapes.release)
    return shapes.named(found, *PLACES)


@dataclass
class Dispatch:
    id: UUID
    charge: str = "0"
    currency: str = "TZS"


@command("warehouse.release.dispatch", permission=OPERATE, audiences=MANAGE)
def release_dispatch(ctx: Context, data: Dispatch) -> dict[str, Any]:
    """The goods went out; the client owes the charge (settlement)."""
    found = shapes.release(releases.dispatch(ctx, data.id, data.charge, data.currency))
    return shapes.named(found, *PLACES)


# As a client.

@dataclass
class Stock:
    warehouse: UUID | None = None


@query("warehouse.stock.mine", permission=STORE, audiences=MANAGE)
def stock_mine(ctx: Context, data: Stock) -> list[dict[str, Any]]:
    """The place's goods in warehouses, maybe in one."""
    found = [shapes.lot(x) for x in store().lots.of_client(ctx.container.id, data.warehouse)]
    return shapes.named(found, *PLACES)


@dataclass
class Request:
    warehouse: UUID
    lines: list[dict[str, Any]]  # lot, quantity
    deliver_to: dict[str, Any] = field(default_factory=dict)
    reference: str = ""
    note: str = ""


@command("warehouse.release.request", permission=STORE, audiences=MANAGE)
def release_request(ctx: Context, data: Request) -> dict[str, Any]:
    """Ask for goods to go out; they are reserved until the warehouse dispatches them. Goods in bond cannot."""
    found = shapes.release(releases.request(ctx, data.warehouse, vars(data)))
    return shapes.named(found, *PLACES)


@query("warehouse.release.mine", permission=STORE, audiences=MANAGE)
def release_mine(ctx: Context, data: Listing) -> dict[str, Any]:
    found = page_of(ctx, lambda after, limit: releases.listed(ctx.container.id, "client", data.status, after, limit),
                    data, shapes.release)
    return shapes.named(found, *PLACES)


@command("warehouse.release.cancel", permission=STORE, audiences=MANAGE)
def release_cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Call off a release not yet dispatched; its goods are free again."""
    found = shapes.release(releases.cancel(ctx, data.id))
    return shapes.named(found, *PLACES)


OPERATIONS = [location_list, location_create, lot_receive, lot_move, lot_count, lot_list, lot_show,
              release_received, release_dispatch, stock_mine, release_request, release_mine, release_cancel]
