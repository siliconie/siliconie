"""A person's cart: offers (inventory variants, subscription plans...) and how many of each, from any places. Prices
are read fresh each time it is shown; they are fixed only when an order is placed."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Invalid, NotFound

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, now, offer, refusals, store


def described(offer_type: str, offer_id: Any) -> dict[str, Any] | None:
    try:
        return offer(offer_type).describe(as_uuid(offer_id))
    except (ValueError, NotFound):
        return None


def for_sale(offer_type: str, offer_id: Any) -> dict[str, Any]:
    """An offer that may be bought now."""
    found = described(offer_type, offer_id)
    if found is None or not found["for_sale"]:
        raise NotFound(code="variant_not_for_sale")
    return found


def check_quantity(found: dict[str, Any], quantity: Decimal) -> None:
    most = found.get("max_quantity")
    if most is not None and quantity > most:
        raise Invalid(fields={"quantity": "more_than_allowed"})


def _mine(ctx: Context, line_id: Any) -> e.CartLine:
    for line in store().carts.of(ctx.actor.id):
        if str(line.id) == str(line_id):
            return line
    raise NotFound(code="cart_line_not_found")


def add(ctx: Context, offer_id: Any, quantity: Any, offer_type: str = e.VARIANT) -> e.CartLine:
    """Put some of an offer in the cart; one already there gets more."""
    with refusals():
        q = rules.quantity(quantity)
    offer_type = offer_type or e.VARIANT
    found = for_sale(offer_type, offer_id)
    why = offer(offer_type).refuse(ctx.actor.id, found)
    if why:
        raise Conflict(code=why)
    s = store()
    lines = s.carts.of(ctx.actor.id)
    for line in lines:
        if line.offer_type == offer_type and line.offer_id == found["id"]:
            with refusals():
                line.quantity = rules.quantity(line.quantity + q)
            check_quantity(found, line.quantity)
            s.carts.save(line)
            return line
    check_quantity(found, q)
    if len(lines) >= rules.MAX_CART:
        raise Conflict(code="cart_full")
    line = e.CartLine(id=uuid4(), person=ctx.actor.id, offer_id=found["id"], container_id=found["place"],
                      quantity=q, added_at=now(), offer_type=offer_type)
    s.carts.add(line)
    return line


def change(ctx: Context, line_id: Any, quantity: Any) -> e.CartLine:
    line = _mine(ctx, line_id)
    with refusals():
        line.quantity = rules.quantity(quantity)
    found = described(line.offer_type, line.offer_id)
    if found is not None:
        check_quantity(found, line.quantity)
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
        info = described(line.offer_type, line.offer_id)
        selling = info is not None and info["for_sale"]
        price = info["price"] if info else e.ZERO
        group = by_place.setdefault(line.container_id, {"place": line.container_id, "lines": [],
                                                        "currency": info["currency"] if info else "",
                                                        "subtotal": e.ZERO})
        available = None if not info or info["available"] is None else info["available"] >= line.quantity
        group["lines"].append({"id": line.id, "offer_type": line.offer_type, "offer": line.offer_id,
                               "variant": line.offer_id if line.offer_type == e.VARIANT else None,
                               "item": info["item"] if info else None, "title": info["title"] if info else "",
                               "kind": info["kind"] if info else "", "options": info["options"] if info else {},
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
