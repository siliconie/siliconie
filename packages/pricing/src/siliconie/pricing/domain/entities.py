"""What pricing keeps. A rate is one line of a place's rate card: for a service (``logistics.delivery``), in an
area (regions and districts, or a circle round a point), in a currency. Its price is a base, plus so much per
kilogram begun and per kilometre, plus surcharges (an amount, or a percent of what came before), never less than
the minimum, and nothing at all when the goods are worth ``free_over`` or more."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0")


@dataclass
class Rate:
    id: UUID
    container_id: UUID
    service: str
    name: str
    area: dict[str, Any]
    currency: str = "TZS"
    base: Decimal = ZERO
    per_kg: Decimal = ZERO
    per_km: Decimal = ZERO
    minimum: Decimal = ZERO
    free_over: Decimal | None = None
    surcharges: list[dict[str, Any]] = field(default_factory=list)
    eta_days: int | None = None
    active: bool = True
    updated_at: datetime | None = None
