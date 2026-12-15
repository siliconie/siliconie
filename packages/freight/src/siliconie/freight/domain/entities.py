"""What freight keeps. A booking is space on a departure (schedules) that a shipper (a place) asked a carrier (the
place running the departure) for: what the cargo is, how heavy and how big, and who receives it. The carrier
confirms it with a bill number (a bill of lading for sea, an air waybill for air) and its charge."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0")
REQUESTED, CONFIRMED, REJECTED, CANCELLED = "requested", "confirmed", "rejected", "cancelled"
LOADED, DEPARTED, ARRIVED, RELEASED = "loaded", "departed", "arrived", "released"
MOVES = {CONFIRMED: LOADED, LOADED: DEPARTED, DEPARTED: ARRIVED, ARRIVED: RELEASED}  # what comes next
OPEN = (REQUESTED, CONFIRMED)


@dataclass
class Booking:
    id: UUID
    container_id: UUID  # the carrier
    shipper_id: UUID
    departure_id: UUID
    mode: str  # sea or air, from the departure's service
    reference: str
    description: str
    kg: Decimal = ZERO
    m3: Decimal = ZERO
    pieces: int = 0
    dangerous: bool = False
    value: Decimal = ZERO  # what the goods are worth, for claims
    currency: str = "TZS"
    consignee_name: str = ""
    consignee_phone: str = ""
    origin: dict[str, Any] = field(default_factory=dict)
    destination: dict[str, Any] = field(default_factory=dict)
    departs_at: datetime | None = None
    status: str = REQUESTED
    bill_number: str = ""
    charge: Decimal = ZERO
    hold_id: UUID | None = None
    steps: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""
    created_at: datetime | None = None
