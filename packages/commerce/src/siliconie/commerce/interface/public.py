"""What anyone may see: an item's reviews and their average, and what offers cost today with the place's sales."""
from __future__ import annotations

from dataclasses import dataclass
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
    offers: list[dict[str, Any]]  # up to 50: {"offer_type", "offer"} (offer_type empty: an inventory variant)


@query("commerce.prices", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def prices(ctx: Context, data: Offers) -> dict[str, Any]:
    """What one of each offer costs today, with the place's sales taken off (codes left out): by offer id,
    ``price``, ``sale_price`` (None when not on sale), ``label`` and ``deals`` (bundles and free delivery it is
    part of)."""
    from decimal import Decimal

    from siliconie.kernel import Invalid

    from ..application import pricing
    from ..application.carts import described
    from ..domain import entities as e

    if not isinstance(data.offers, list) or len(data.offers) > 50:
        raise Invalid(fields={"offers": "too_many"})
    by_place: dict[Any, list[dict[str, Any]]] = {}
    infos: dict[str, dict[str, Any]] = {}
    for raw in data.offers:
        kind = str((raw or {}).get("offer_type") or e.VARIANT)
        info = described(kind, (raw or {}).get("offer"))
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
    return {"offers": out}


OPERATIONS = [reviews, prices]
