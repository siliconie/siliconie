"""Lots (``manage``): making lots, recording what happens to them, splitting and combining, recalling, and
checking a lot's history holds together."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import keeping
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain import rules

MANAGE = ["manage"]
READ, WRITE, RECALL = "lots.read", "lots.manage", "lots.recall"
PERMISSIONS = [READ, WRITE, RECALL]


def shape(x: e.Lot) -> dict[str, Any]:
    return {"id": x.id, "code": x.code, "product": x.product, "quantity": x.quantity, "unit": x.unit,
            "origin": x.origin, "region": x.region, "lat": x.lat, "lng": x.lng, "attributes": x.attributes,
            "public": x.public, "status": x.status, "created_at": x.created_at}


def entry(x: e.Event) -> dict[str, Any]:
    return {"seq": x.seq, "kind": x.kind, "at": x.at, "by": x.by, "data": x.data, "note": x.note, "hash": x.hash}


@dataclass
class Make:
    product: str
    quantity: str
    unit: str = "kg"
    origin: str = ""  # a farm, a mine, a supplier
    region: str = ""
    lat: float | None = None
    lng: float | None = None
    attributes: dict[str, Any] | None = None  # {"grade": "AA", "moisture": "11%"}
    public: bool = False  # anyone with the code may trace it
    note: str = ""


@command("lots.lot.create", permission=WRITE, audiences=MANAGE)
def create(ctx: Context, data: Make) -> dict[str, Any]:
    with refusals():
        return shape(keeping.create(ctx, vars(data)))


@dataclass
class Filter:
    status: str = ""
    product: str = ""


@query("lots.lot.list", permission=READ, audiences=MANAGE)
def lot_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return {"items": [shape(x) for x in store().lots.of(ctx.container.id, status=data.status,
                                                         product=data.product)]}


@dataclass
class One:
    id: UUID


def _related(links: list[e.Link], key: str) -> list[dict[str, Any]]:
    out = []
    for link in links:
        y = store().lots.get(getattr(link, key))
        if y is not None:
            out.append({"id": y.id, "code": y.code, "product": y.product, "how": link.kind,
                        "quantity": link.quantity})
    return out


@query("lots.lot.show", permission=READ, audiences=MANAGE)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A lot with its history, what went into it and what was made from it."""
    with refusals():
        x = keeping.lot(ctx, data.id)
    return {**shape(x), "history": [entry(y) for y in store().events.of(x.id)],
            "from": _related(store().links.parents(x.id), "parent_id"),
            "into": _related(store().links.children(x.id), "child_id")}


@dataclass
class Record:
    lot: UUID
    kind: str  # moved, stored, tested, graded, packed, sold, used or note
    note: str = ""
    data: dict[str, Any] | None = None  # {"to": "Warehouse B"}, {"moisture": "11%"}
    quantity: str | None = None  # for sold and used: how much left the lot


@command("lots.lot.record", permission=WRITE, audiences=MANAGE)
def record(ctx: Context, data: Record) -> dict[str, Any]:
    """Add to a lot's history. Entries are never changed or removed."""
    with refusals():
        return entry(keeping.record(ctx, data.lot, data.kind, {"note": data.note, "data": data.data,
                                                               "quantity": data.quantity}))


@dataclass
class Split:
    id: UUID
    parts: list[dict[str, Any]]  # [{"quantity", "product", "note"}]
    note: str = ""


@command("lots.lot.split", permission=WRITE, audiences=MANAGE)
def split(ctx: Context, data: Split) -> dict[str, Any]:
    """Split a lot into smaller lots; what's left stays in it."""
    with refusals():
        return {"items": [shape(x) for x in keeping.split(ctx, data.id, data.parts, data.note)]}


@dataclass
class Combine:
    inputs: list[dict[str, Any]]  # [{"lot", "quantity"}], all of a lot when no quantity
    how: str = "merge"  # merge (the same thing together) or process (into something new)
    product: str = ""
    quantity: str | None = None  # what came out; needed when processing
    unit: str = ""
    attributes: dict[str, Any] | None = None
    public: bool | None = None
    note: str = ""


@command("lots.lot.combine", permission=WRITE, audiences=MANAGE)
def combine(ctx: Context, data: Combine) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if v is not None}
    with refusals():
        return shape(keeping.combine(ctx, given))


@dataclass
class Recall:
    id: UUID
    reason: str


@command("lots.lot.recall", permission=RECALL, audiences=MANAGE)
def recall(ctx: Context, data: Recall) -> dict[str, Any]:
    """Recall a lot and every lot made from it."""
    with refusals():
        return {"items": [shape(x) for x in keeping.recall(ctx, data.id, data.reason)]}


@query("lots.lot.check", permission=READ, audiences=MANAGE)
def check(ctx: Context, data: One) -> dict[str, Any]:
    """Whether a lot's history holds together: nothing missing, out of order or changed."""
    with refusals():
        x = keeping.lot(ctx, data.id)
    found = rules.problems(store().events.of(x.id))
    return {"sound": not found, "problems": found}


OPERATIONS = [create, lot_list, show, record, split, combine, recall, check]
