"""Lots. A lot is a batch someone can point at: a harvest of coffee, a pallet of cement, a tank of milk, a bag of
ore. It has a code, a product, a quantity and where it came from. Everything that happens to it is added to its
history, each entry sealed with the one before, so changing history afterwards shows. A lot can be split into
smaller lots, or lots combined or processed into a new one; those links let a recall reach everything made from a
bad lot, and let anyone with the code trace a public lot back to where it started."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ACTIVE, USED, RECALLED = "active", "used", "recalled"
CREATED, SPLIT, COMBINED, RECALL = "created", "split", "combined", "recalled"
KINDS = ("moved", "stored", "tested", "graded", "packed", "sold", "used", "note")  # what people record
TAKES = ("sold", "used")  # these take quantity out of the lot
LINKS = ("split", "merge", "process")
MOST_PARTS = 50


@dataclass
class Lot:
    id: UUID
    container_id: UUID
    code: str
    product: str
    quantity: Decimal
    unit: str = "kg"
    origin: str = ""
    region: str = ""
    lat: float | None = None
    lng: float | None = None
    attributes: dict = field(default_factory=dict)
    public: bool = False
    status: str = ACTIVE
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Link:
    parent_id: UUID
    child_id: UUID
    kind: str
    quantity: Decimal


@dataclass
class Event:
    id: UUID
    lot_id: UUID
    container_id: UUID
    seq: int
    kind: str
    at: datetime
    by: UUID | None
    data: dict = field(default_factory=dict)
    note: str = ""
    prev: str = ""
    hash: str = ""
