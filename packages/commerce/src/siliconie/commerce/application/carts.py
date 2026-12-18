"""A person's cart: offers (inventory variants, subscription plans...) and how many of each, from any places. Prices
are read fresh each time it is shown; they are fixed only when an order is placed."""
from __future__ import annotations

from datetime import datetime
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


def _slot(found: dict[str, Any], slot: Any) -> datetime | None:
    """A service booked by the slot needs one, as an ISO time with its offset; anything else takes none."""
    if not found.get("bookable"):
        if slot not in (None, ""):
            raise Invalid(fields={"slot": "not_bookable"})
        return None
    try:
        at = slot if isinstance(slot, datetime) else datetime.fromisoformat(str(slot or ""))
    except ValueError:
        raise Invalid(fields={"slot": "required" if slot in (None, "") else "invalid"}) from None
    if at.tzinfo is None:
        raise Invalid(fields={"slot": "invalid"})
    return at


def add(ctx: Context, offer_id: Any, quantity: Any, offer_type: str = e.VARIANT, slot: Any = None) -> e.CartLine:
    """Put some of an offer in the cart; one already there gets more. A service booked by the slot needs its
    ``slot``; adding it again with another slot moves it there (the slot is held at checkout)."""
    with refusals():
        q = rules.quantity(quantity)
    offer_type = offer_type or e.VARIANT
    found = for_sale(offer_type, offer_id)
    why = offer(offer_type).refuse(ctx.actor.id, found)
    if why:
        raise Conflict(code=why)
    at = _slot(found, slot)
    s = store()
    lines = s.carts.of(ctx.actor.id)
    for line in lines:
        if line.offer_type == offer_type and line.offer_id == found["id"] and at is not None:
            line.slot = at
            line.quantity = q
            check_quantity(found, q)
            s.carts.save(line)
            return line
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
                      quantity=q, added_at=now(), offer_type=offer_type, slot=at)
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


def show(ctx: Context, codes: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The cart by place, each with its lines at today's prices (less the place's sales) and what they come to,
    less what promotions and the code given for the place (``codes``, by place id) take off. A code that cannot
    be used is said in ``code_error`` (and ``code_message``), not refused."""
    from siliconie.container.interface import api as containers
    from siliconie.kernel import Conflict, message_text

    from . import pricing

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
                               "slot": line.slot,
                               "variant": line.offer_id if line.offer_type == e.VARIANT else None,
                               "item": info["item"] if info else None, "title": info["title"] if info else "",
                               "kind": info["kind"] if info else "", "options": info["options"] if info else {},
                               "quantity": line.quantity, "unit_price": price,
                               "total": rules.money(price * line.quantity), "for_sale": selling,
                               "available": available, "categories": (info or {}).get("categories") or []})
        if selling:
            group["subtotal"] += rules.money(price * line.quantity)
    codes = codes if isinstance(codes, dict) else {}
    for place, group in by_place.items():
        selling = [x for x in group["lines"] if x["for_sale"]]
        wanted = str(codes.get(str(place)) or "").strip()
        asked = [pricing.line_of(x["id"], x["offer_type"], x["offer"], {"item": x["item"],
                                 "categories": x.pop("categories", [])}, x["quantity"], x["unit_price"])
                 for x in selling]
        group.update({"discount": e.ZERO, "discount_note": "", "free_delivery": False, "code": wanted or None,
                      "code_error": None, "code_message": None})
        try:
            found = pricing.priced(place, ctx.actor.id, group["currency"], asked, wanted)
        except Conflict as exc:
            group["code_error"], group["code_message"] = exc.code, message_text(exc.code, ctx.locale)
            found = pricing.priced(place, ctx.actor.id, group["currency"], asked)
        subtotal = e.ZERO
        for x in group["lines"]:
            x.pop("categories", None)
            sale = (found["lines"] or {}).get(str(x["id"])) or {}
            x.update({"list_price": None, "promotion": None, "deals": list(sale.get("deals") or [])})
            if sale.get("unit_price") is not None and sale["unit_price"] < x["unit_price"]:
                x.update({"list_price": x["unit_price"], "promotion": sale.get("label") or None,
                          "unit_price": sale["unit_price"]})
                x["total"] = rules.money(x["unit_price"] * x["quantity"])
            if x["for_sale"]:
                subtotal += x["total"]
        group["subtotal"] = subtotal
        group["discount"] = min(rules.money(found["discount"]), subtotal)
        group["discount_note"] = str(found.get("note") or "")
        group["free_delivery"] = bool(found.get("free_delivery"))
        group["total"] = subtotal - group["discount"]
    places = containers.containers_of(list(by_place))
    for place, group in by_place.items():
        there = places.get(place)
        group["name"] = (there.display_name or there.name) if there else ""
    return list(by_place.values())
