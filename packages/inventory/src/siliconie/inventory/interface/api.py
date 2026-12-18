"""What other packages may ask of inventory: describe what is for sale, hold stock while a buyer pays, record the
sale, and hand over digital goods. ``there`` is a context in the item's place.

    from siliconie.inventory.interface import api as inventory

    inventory.describe(there, item_id)
    inventory.reserve(there, [{"variant": v, "quantity": "2"}], "order:123", minutes=15)
    inventory.commit(there, "order:123")          # paid: the sale moves stock
    inventory.release(there, "order:123")         # not paid
    inventory.deliver(there, v, buyer, "order:123:1")

    @on("inventory.item.changed")      # also .published and .archived: refresh what shows the item
    def changed(ctx, event): ...
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import bookings, digital, stock
from ..application.ports import store
from ..domain import entities as e
from . import shapes


def describe(item_id: UUID) -> dict[str, Any] | None:
    """What an item is and costs, for showing it elsewhere (such as a listing): never its cost. None if it does
    not exist."""
    s = store()
    item = s.items.get(item_id)
    if item is None:
        return None
    variants = s.variants.of(item.id)
    out = shapes.item(item, [v for v in variants if v.active], [], stock=False)
    out["place"] = item.container_id
    out["available"] = available([v.id for v in variants if v.active]) if item.tracked else None
    path: list[str] = []
    ids: list[str] = []
    category, seen = item.category_id, set()
    while category is not None and category not in seen and len(path) < 8:
        seen.add(category)
        found = s.categories.get(category)
        if found is None:
            break
        path.insert(0, found.name)
        ids.insert(0, str(found.id))
        category = found.parent_id
    out["category_path"] = path  # the category's names, top first
    out["categories"] = ids  # and their ids, top first
    return out


def variant(variant_id: UUID) -> dict[str, Any] | None:
    """One variant with its item's title, kind, status and currency; None if it does not exist."""
    s = store()
    v = s.variants.get(variant_id)
    item = s.items.get(v.item_id) if v is not None else None
    if v is None or item is None:
        return None
    return {**shapes.variant(v, item, stock=False), "item": item.id, "title": item.title, "kind": item.kind,
            "status": item.status, "place": item.container_id, "tracked": item.tracked,
            "available": None if not item.tracked else str(v.available), "bookable": bookings.bookable(item),
            "cover": item.pictures[0] if item.pictures else None}


def available(variant_ids: list[UUID]) -> dict[UUID, bool]:
    """Whether each variant can be sold now: untracked ones always; tracked ones with stock left."""
    s = store()
    found = s.variants.many(variant_ids)
    owners = s.items.many([v.item_id for v in found.values()])
    return {vid: (v.active and owners[v.item_id].status == e.ACTIVE and
                  (not owners[v.item_id].tracked or v.available > 0)) for vid, v in found.items()}


def reserve(there: Context, lines: list[dict[str, Any]], reference: str, minutes: int = 15) -> list[dict]:
    """Hold stock for ``reference`` (such as an order) for some minutes: all lines or none. Refused with
    ``out_of_stock`` only where the place refuses selling past zero."""
    return [shapes.reservation(r) for r in stock.reserve(there, lines, reference, minutes)]


def extend(there: Context, reference: str, until: Any) -> int:
    """Keep what ``reference`` holds (stock and booked slots) until ``until``, at most a week from now."""
    return stock.extend(there, reference, until)


def release(there: Context, reference: str) -> int:
    """Let go of what ``reference`` holds. Answers how many lines were released."""
    return stock.release(there, reference)


def commit(there: Context, reference: str, lines: list[dict[str, Any]] | None = None) -> list[dict]:
    """Record the sale of what ``reference`` holds, or of ``lines`` when nothing is held. Once per reference."""
    return [shapes.movement(m) for m in stock.commit(there, reference, lines)]


def void(there: Context, reference: str) -> list[dict]:
    """Put back what a sale took. Once per reference."""
    return [shapes.movement(m) for m in stock.void(there, reference)]


def put_back(there: Context, variant_id: UUID, quantity: Any, reference: str, note: str = "") -> list[dict]:
    """Stock a buyer returned comes back onto the shelf (a ``return``). Untracked items, and items kept in batches
    (whose lot a person must say), answer nothing."""
    from siliconie.kernel import Invalid

    v = store().variants.get(variant_id)
    item = store().items.get(v.item_id) if v is not None else None
    if item is None or not item.tracked or item.batches:
        return []
    try:
        return [shapes.movement(m) for m in stock.move(there, variant_id, e.RETURN, quantity, note=note,
                                                       reference=reference)]
    except Invalid:
        return []


def deliver(there: Context, variant_id: UUID, person: UUID, reference: str) -> list[dict[str, Any]]:
    """Hand a buyer the digital goods of a sold variant, once per ``reference``. Refused with ``keys_run_out``
    when a key pool is empty; try again once keys are added."""
    s = store()
    out = []
    for g in digital.deliver(there, variant_id, person, reference):
        out.append(shapes.grant(g, s.items.get(g.item_id), s.deliverables.get(g.deliverable_id)))
    return out


def revoke(there: Context, reference: str) -> int:
    """Take back the digital goods a sale handed over, such as after a refund."""
    return digital.revoke(there, reference)



def book(there: Context, variant_id: UUID, starts_at: Any, quantity: Any, reference: str, person: UUID | None,
         minutes: int = 30) -> dict[str, Any]:
    """Hold a bookable service's slot (``starts_at``, an ISO time with its offset) for ``reference`` while it is paid
    for. Refused with ``slot_not_offered`` or ``slot_full``. Once per reference and variant."""
    from decimal import Decimal

    return shapes.booking(bookings.hold(there, variant_id, starts_at, Decimal(str(quantity)), reference, person,
                                        minutes))


def confirm_bookings(there: Context, reference: str) -> int:
    """What ``reference`` holds was paid for: its slots are booked."""
    return len(bookings.confirm(there, reference))


def release_bookings(there: Context, reference: str) -> int:
    """Let go of the slots ``reference`` holds, and free those it booked (such as for an order called off)."""
    return len(bookings.release(there, reference)) + len(bookings.cancel(there, reference))
