"""For other packages (kitchen): a place's recipe, its price and what a portion costs."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from ..application import cooking
from ..application.ports import store


def recipe(place: UUID, key: UUID) -> dict[str, Any] | None:
    x = store().recipes.get(key)
    if x is None or x.container_id != place:
        return None
    return {"id": x.id, "name": x.name, "category": x.category, "price": x.price, "active": x.active,
            "on_menu": x.on_menu, "portion_cost": Decimal(cooking.costed(x)["portion_cost"]),
            "prep_minutes": x.prep_minutes}
