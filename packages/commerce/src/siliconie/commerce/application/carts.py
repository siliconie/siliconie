"""A person's cart: inventory variants and how many of each, from any places. Prices are read fresh each time
it is shown; they are fixed only when an order is placed."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, NotFound

from siliconie.inventory.interface import api as inventory

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, now, refusals, store


def for_sale(variant_id: Any) -> dict[str, Any]:
    """A variant that may be bought now: active, of an active item."""
    try:
        found = inventory.variant(as_uuid(variant_id))
    except ValueError:
        found = None
    if found is None or not found["active"] or found["status"] != "active":
        raise NotFound(code="variant_not_for_sale")
    return found


def _mine(ctx: Context, line_id: Any) -> e.CartLine:
    for line in store().carts.of(ctx.actor.id):
        if str(line.id) == str(line_id):
            return line
    raise NotFound(code="cart_line_not_found")


def add(ctx: Context, variant_id: Any, quantity: Any) -> e.CartLine:
    """Put some of a variant in the cart; one already there gets more."""
    with refusals():
        q = rules.quantity(quantity)
    found = for_sale(variant_id)
    s = store()
    lines = s.carts.of(ctx.actor.id)
    for line in lines:
        if line.variant_id == found["id"]:
            with refusals():
                line.quantity = rules.quantity(line.quantity + q)
            s.carts.save(line)
            return line
    if len(lines) >= rules.MAX_CART:
        raise Conflict(code="cart_full")
    line = e.CartLine(id=uuid4(), person=ctx.actor.id, variant_id=found["id"], container_id=found["place"],
                      quantity=q, added_at=now())
    s.carts.add(line)
    return line


def change(ctx: Context, line_id: Any, quantity: Any) -> e.CartLine:
    line = _mine(ctx, line_id)
    with refusals():
        line.quantity = rules.quantity(quantity)
    store().carts.save(line)
    return line


def remove(ctx: Context, line_id: Any) -> None:
    store().carts.delete([_mine(ctx, line_id).id])


def clear(ctx: Context) -> int:
    lines = store().carts.of(ctx.actor.id)
    store().carts.delete([x.id for x in lines])
    return len(lines)


def show(ctx: Context) -> list[dict[str, Any]]:
    """The cart by place, each with its lines at today's prices and what they come to."""
    from siliconie.container.interface import api as containers

    by_place: dict[UUID, dict[str, Any]] = {}
    for line in store().carts.of(ctx.actor.id):
        info = inventory.variant(line.variant_id)
        selling = info is not None and info["active"] and info["status"] == "active"
        price = Decimal(info["price"]) if info else e.ZERO
        group = by_place.setdefault(line.container_id, {"place": line.container_id, "lines": [],
                                                        "currency": info["currency"] if info else "",
                                                        "subtotal": e.ZERO})
        available = None if not info or info["available"] is None else Decimal(info["available"]) >= line.quantity
        group["lines"].append({"id": line.id, "variant": line.variant_id, "item": info["item"] if info else None,
                               "title": info["title"] if info else "", "options": info["options"] if info else {},
                               "quantity": line.quantity, "unit_price": price,
                               "total": rules.money(price * line.quantity), "for_sale": selling,
                               "available": available})
        if selling:
            group["subtotal"] += rules.money(price * line.quantity)
    places = containers.containers_of(list(by_place))
    for place, group in by_place.items():
        there = places.get(place)
        group["name"] = (there.display_name or there.name) if there else ""
    return list(by_place.values())
