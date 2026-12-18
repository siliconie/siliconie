"""An active item, for anyone, signed in or not: what it is and what it costs. Never its cost, its stock ledger or a
draft."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, NotFound, query
from siliconie.kernel.isolation import system_context

from ..application import bookings
from ..application.ports import store
from ..domain import entities as e
from . import shapes

LOOK = "inventory.public"
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class ById:
    id: UUID


@query("inventory.public.item", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def item(ctx: Context, data: ById) -> dict[str, Any]:
    """An active item with its variants and whether each is available; deliverables are named, not given."""
    s = store()
    found = s.items.get(data.id)
    if found is None or found.status != e.ACTIVE:
        raise NotFound(code="item_not_found")
    variants = [v for v in s.variants.of(found.id) if v.active]
    out = shapes.item(found, variants, [], stock=False)
    for v, shown in zip(variants, out["variants"]):
        shown["available"] = (not found.tracked) or v.available > 0
    out["deliverables"] = [{"kind": d.kind, "label": d.label} for d in s.deliverables.of(found.id)]
    out["place"] = found.container_id
    return out


@dataclass
class Slots:
    item: UUID
    first: date | None = None  # empty: today, where the place is
    days: int = 7


@query("inventory.public.slots", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def slots(ctx: Context, data: Slots) -> dict[str, Any]:
    """A published service's slots to book, from a day, each with how many places are left."""
    found = store().items.get(data.item)
    if found is None or found.status != e.ACTIVE:
        raise NotFound(code="item_not_found")
    with system_context(found.container_id) as there:
        free = bookings.slots(there, found.id, data.first, data.days)
    return {"time_zone": str(bookings.zone(there)),
            "items": [{**x, "left": shapes.qty(x["left"])} for x in free]}


OPERATIONS = [item, slots]
