"""What anyone may see: an item's reviews and their average, and what offers cost today with the place's sales."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, page_of, query

from ..application.ports import store
from . import shapes

LOOK = "commerce.public"
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class ByItem(Page):
    item: UUID | None = None


@query("commerce.reviews", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def reviews(ctx: Context, data: ByItem) -> dict[str, Any]:
    """An item's reviews by people who bought it, with how many there are and their average."""
    from siliconie.identity.interface import api as identity

    s = store()
    count, average = s.reviews.summary(data.item) if data.item else (0, None)

    def shape(r) -> dict[str, Any]:
        person = identity.actor(r.person)
        name = (person.display_name if person else "").split(" ")[0]
        return shapes.review(r, name)

    out = page_of(ctx, lambda after, limit: s.reviews.of_item(data.item, after, limit) if data.item else [], data,
                  shape)
    return {**out, "count": count, "average": None if average is None else str(average)}




@dataclass
class Offers:
    offers: list[dict[str, Any]] = field(default_factory=list)  # up to 50: {"offer_type", "offer"} (offer_type
    # empty: an inventory variant)
    items: list[dict[str, Any]] = field(default_factory=list)  # up to 50: {"offer_type", "item"}, such as an
    # inventory item, priced at its lowest offer (for cards in a list)


@query("commerce.prices", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def prices(ctx: Context, data: Offers) -> dict[str, Any]:
    """What one of each offer costs today, with the place's sales taken off (codes left out): by offer id,
    ``price``, ``sale_price`` (None when not on sale), ``label`` and ``deals`` (bundles and free delivery it is
    part of)."""
    from decimal import Decimal

    from siliconie.kernel import Invalid, NotFound

    from ..application import pricing
    from ..application.ports import as_uuid, offer
    from ..application.carts import described
    from ..domain import entities as e

    if not isinstance(data.offers, list) or len(data.offers) > 50:
        raise Invalid(fields={"offers": "too_many"})
    if not isinstance(data.items, list) or len(data.items) > 50:
        raise Invalid(fields={"items": "too_many"})
    wanted: list[tuple[str, Any]] = [(str((raw or {}).get("offer_type") or e.VARIANT), (raw or {}).get("offer"))
                                     for raw in data.offers]
    asked = {str(o) for _, o in wanted}
    of_item: dict[str, list[str]] = {}
    for raw in data.items:
        kind = str((raw or {}).get("offer_type") or e.VARIANT)
        try:
            ids = offer(kind).offers_of(as_uuid((raw or {}).get("item")))[:20]
        except (ValueError, NotFound):
            continue
        of_item[str((raw or {}).get("item"))] = [str(x) for x in ids]
        wanted += [(kind, x) for x in ids]
    by_place: dict[Any, list[dict[str, Any]]] = {}
    infos: dict[str, dict[str, Any]] = {}
    for kind, offer_id in wanted:
        if str(offer_id) in infos:
            continue
        info = described(kind, offer_id)
        if not info or not info["for_sale"]:
            continue
        infos[str(info["id"])] = info
        by_place.setdefault(info["place"], []).append(
            pricing.line_of(info["id"], kind, info["id"], info, Decimal("1"), Decimal(info["price"])))
    out: dict[str, Any] = {}
    for place, lines in by_place.items():
        found = pricing.priced(place, None, infos[lines[0]["key"]]["currency"], lines)
        for x in lines:
            sale = (found["lines"] or {}).get(x["key"]) or {}
            lower = sale.get("unit_price")
            on_sale = lower is not None and Decimal(str(lower)) < x["unit_price"]
            out[x["key"]] = {"price": shapes.money(x["unit_price"]), "currency": infos[x["key"]]["currency"],
                             "sale_price": shapes.money(Decimal(str(lower))) if on_sale else None,
                             "label": (sale.get("label") or None) if on_sale else None,
                             "deals": list(sale.get("deals") or [])}
    items: dict[str, Any] = {}
    for item, ids in of_item.items():
        found = [out[x] for x in ids if x in out]
        sales = [x for x in found if x["sale_price"] is not None]
        if not found:
            continue
        lowest = min(sales, key=lambda x: Decimal(x["sale_price"])) if sales else None
        items[item] = {"currency": found[0]["currency"],
                       "sale_price": lowest["sale_price"] if lowest else None,
                       "price": lowest["price"] if lowest else min((x["price"] for x in found), key=Decimal),
                       "label": lowest["label"] if lowest else None,
                       "deals": sorted({d for x in found for d in x["deals"]})}
    return {"offers": {x: v for x, v in out.items() if x in asked}, "items": items}


OPERATIONS = [reviews, prices]
