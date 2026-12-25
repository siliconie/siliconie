"""Kitchen orders. A waiter or the counter takes an order (dine in at a table, takeaway, or delivery) of dishes from
the place's recipes, each priced and costed as it was when ordered. The kitchen moves it new -> preparing -> ready,
and it's served; it can be cancelled until it's served, unless it's paid. Paying records how."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

CHANNELS = ("dine_in", "takeaway", "delivery")
NEW, PREPARING, READY, SERVED, CANCELLED = "new", "preparing", "ready", "served", "cancelled"
OPEN = (NEW, PREPARING, READY)
MOVES = {NEW: (PREPARING, READY, CANCELLED), PREPARING: (READY, CANCELLED), READY: (SERVED, CANCELLED),
         SERVED: (), CANCELLED: ()}
METHODS = ("cash", "mobile_money", "card", "other")
MOST_LINES = 60


@dataclass
class Order:
    id: UUID
    container_id: UUID
    number: int
    channel: str = "dine_in"
    label: str = ""  # a table, a name, a phone
    status: str = NEW
    note: str = ""
    lines: list[dict] = field(default_factory=list)  # [{"recipe", "name", "quantity", "price", "cost", "note"}]
    total: Decimal = Decimal("0")
    cost: Decimal = Decimal("0")
    paid: bool = False
    method: str = ""
    reference: str = ""  # the till's own, so a retried order is taken once
    taken_by: UUID | None = None
    created_at: datetime | None = None
    ready_at: datetime | None = None
    served_at: datetime | None = None
    cancel_reason: str = ""
