"""What anyone may read, signed in or not: a place's menu, without costs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, NotFound, query
from siliconie.kernel.isolation import system_context

from ..application.ports import store

VIEW = "recipes.view"
LIMITS = (Limit(600, 60, per="address"),)


@dataclass
class Place:
    place: UUID


@query("recipes.public.menu", permission=VIEW, anonymous=True, limits=LIMITS)
def menu(ctx: Context, data: Place) -> dict[str, Any]:
    """What's on the menu, by category."""
    try:
        with system_context(data.place):
            items = [x for x in store().recipes.of(data.place) if x.on_menu and x.active]
    except LookupError:
        raise NotFound(code="no_such_recipe") from None
    by: dict[str, list[dict[str, Any]]] = {}
    for x in items:
        by.setdefault(x.category, []).append({"id": x.id, "name": x.name, "description": x.description,
                                              "price": x.price, "allergens": x.allergens,
                                              "prep_minutes": x.prep_minutes})
    return {"categories": [{"name": k, "items": v} for k, v in by.items()]}


OPERATIONS = [menu]
