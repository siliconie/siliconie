"""What a warehouse keeps. Locations are where goods stand (a rack, the floor, a cold room, a bonded area). A lot
is goods of one kind received for a client place, at one location; goods awaiting customs (a declaration not
yet cleared) are held in bond. Every receipt, move, count and release is a movement. A release is a client asking
for goods to go out; what it asks for is reserved until it is dispatched or cancelled."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0")
KINDS = ("rack", "floor", "cold", "bonded")
RECEIVED, MOVED, COUNTED, RELEASED, CLEARED = "received", "moved", "counted", "released", "cleared"
REQUESTED, DISPATCHED, CANCELLED = "requested", "dispatched", "cancelled"


@dataclass
class Location:
    id: UUID
    container_id: UUID
    code: str
    kind: str = "rack"
    note: str = ""
    active: bool = True


@dataclass
class Lot:
    id: UUID
    container_id: UUID  # the warehouse
    client_id: UUID
    sku: str
    description: str
    location_id: UUID
    unit: str = ""
    quantity: Decimal = ZERO
    reserved: Decimal = ZERO
    reference: str = ""
    declaration_id: UUID | None = None
    held: bool = False  # in bond until customs clears its declaration
    received_at: datetime | None = None

    @property
    def free(self) -> Decimal:
        return self.quantity - self.reserved


@dataclass
class Movement:
    id: UUID
    container_id: UUID
    client_id: UUID
    lot_id: UUID
    kind: str
    quantity: Decimal
    from_location: UUID | None = None
    to_location: UUID | None = None
    reference: str = ""
    note: str = ""
    at: datetime | None = None


@dataclass
class Release:
    id: UUID
    container_id: UUID
    client_id: UUID
    lines: list[dict[str, Any]] = field(default_factory=list)  # lot, quantity
    deliver_to: dict[str, Any] = field(default_factory=dict)
    reference: str = ""
    note: str = ""
    status: str = REQUESTED
    charge: Decimal = ZERO
    created_at: datetime | None = None
    dispatched_at: datetime | None = None
