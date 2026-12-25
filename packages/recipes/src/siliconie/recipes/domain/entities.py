"""Recipes. A recipe (a dish, a loaf, a batch of juice) lists its ingredients, each a quantity at a cost per unit,
and how many portions it makes. One portion costs the total divided by the portions; its margin is the price less
that. A recipe on the menu is shown to anyone, without its costs."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

MOST_LINES = 80


@dataclass
class Recipe:
    id: UUID
    container_id: UUID
    name: str
    category: str = ""
    portions: int = 1
    price: Decimal = Decimal("0")
    description: str = ""
    method: str = ""
    lines: list[dict] = field(default_factory=list)  # [{"name", "quantity", "unit", "unit_cost"}]
    allergens: list[str] = field(default_factory=list)
    prep_minutes: int | None = None
    on_menu: bool = False
    active: bool = True
    sort_order: int = 0
    created_at: datetime | None = None
