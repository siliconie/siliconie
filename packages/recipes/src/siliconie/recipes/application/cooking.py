"""Setting recipes up and working out what they cost."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store


def recipe(ctx: Context, key: Any) -> e.Recipe:
    x = store().recipes.get(as_uuid(key, "recipe") or UUID(int=0))
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_recipe")
    return x


def set_recipe(ctx: Context, key: Any, given: dict[str, Any]) -> e.Recipe:
    if key is None:
        x, new = e.Recipe(id=new_id(), container_id=ctx.container.id, name="", created_at=now()), True
    else:
        x, new = recipe(ctx, key), False
    if new or "name" in given:
        x.name = rules.text(given.get("name"), "name", 160, needed=True)
    for k, limit in (("category", 60), ("description", 1000), ("method", 20_000)):
        if k in given:
            setattr(x, k, rules.text(given[k], k, limit) if k != "method" else str(given[k] or "")[:limit])
    if "portions" in given:
        n = int(rules.number(given["portions"], "portions", "1"))
        if not 1 <= n <= 10_000:
            raise Rejected("portions", "out_of_range")
        x.portions = n
    if "price" in given:
        x.price = rules.number(given["price"], "price")
    if "lines" in given:
        x.lines = rules.lines(given["lines"], e.MOST_LINES)
    if "allergens" in given:
        raw = given["allergens"] or []
        if not isinstance(raw, list) or len(raw) > 20:
            raise Rejected("allergens", "invalid")
        x.allergens = [a for a in (rules.text(v, "allergens", 40) for v in raw) if a]
    if "prep_minutes" in given:
        x.prep_minutes = int(rules.number(given["prep_minutes"], "prep_minutes", "1")) \
            if given["prep_minutes"] not in (None, "") else None
    for k in ("on_menu", "active"):
        if k in given:
            setattr(x, k, bool(given[k]))
    if "sort_order" in given:
        x.sort_order = int(given["sort_order"])
    if x.on_menu and x.price <= 0:
        raise Rejected("price", "menu_needs_a_price")
    (store().recipes.add if new else store().recipes.save)(x)
    ctx.changed("recipes.recipe", resource=x.id)
    return x


def costed(x: e.Recipe) -> dict[str, Any]:
    return rules.costing(x.lines, x.portions, x.price)


def price_for(ctx: Context, key: Any, margin: Any) -> dict[str, Any]:
    x = recipe(ctx, key)
    target = rules.number(margin, "margin", "0.1")
    round_to = Decimal(str(ctx.settings("recipes.round_prices_to") or 0))
    portion = costed(x)["portion_cost"]
    return {"portion_cost": portion, "margin_percent": target, "price": rules.price_for(portion, target, round_to)}
