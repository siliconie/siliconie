"""Recipes (``manage``): the place's staff write recipes with their ingredients and costs, see their margins, and
work out a price for a margin."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import cooking
from ..application.ports import refusals, store
from ..domain import entities as e

MANAGE = ["manage"]
READ, WRITE = "recipes.read", "recipes.manage"
PERMISSIONS = [READ, WRITE]


def shape(x: e.Recipe) -> dict[str, Any]:
    from ..domain import rules

    return {"id": x.id, "name": x.name, "category": x.category, "portions": x.portions, "price": x.price,
            "description": x.description, "method": x.method, "allergens": x.allergens,
            "prep_minutes": x.prep_minutes, "on_menu": x.on_menu, "active": x.active, "sort_order": x.sort_order,
            "lines": [{**y, "cost": str(rules.line_cost(y))} for y in x.lines], **cooking.costed(x)}


@dataclass
class Nothing:
    pass


@query("recipes.recipe.list", permission=READ, audiences=MANAGE)
def recipe_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shape(x) for x in store().recipes.of(ctx.container.id)]}


@dataclass
class RecipeSet:
    id: UUID | None = None  # none: a new recipe
    name: str | None = None
    category: str | None = None
    portions: int | None = None
    price: str | None = None
    description: str | None = None
    method: str | None = None
    lines: list[dict[str, Any]] | None = None  # [{"name", "quantity", "unit", "unit_cost"}]
    allergens: list[str] | None = None
    prep_minutes: int | None = None
    on_menu: bool | None = None
    active: bool | None = None
    sort_order: int | None = None


@command("recipes.recipe.set", permission=WRITE, audiences=MANAGE)
def recipe_set(ctx: Context, data: RecipeSet) -> dict[str, Any]:
    given = {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}
    with refusals():
        return shape(cooking.set_recipe(ctx, data.id, given))


@dataclass
class One:
    id: UUID


@query("recipes.recipe.show", permission=READ, audiences=MANAGE)
def recipe_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shape(cooking.recipe(ctx, data.id))


@dataclass
class PriceFor:
    id: UUID
    margin: str  # the percent of the price to keep, such as 65


@query("recipes.price_for", permission=READ, audiences=MANAGE)
def price_for(ctx: Context, data: PriceFor) -> dict[str, Any]:
    """The price that keeps a margin, rounded up as the place says."""
    with refusals():
        return cooking.price_for(ctx, data.id, data.margin)


OPERATIONS = [recipe_list, recipe_set, recipe_show, price_for]
