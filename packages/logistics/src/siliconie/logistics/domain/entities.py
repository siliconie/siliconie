"""What logistics keeps. A carrier is a place that delivers (a shop with its own riders, or a delivery company),
with zones it serves and their rates, its drivers and vehicles. A shipment carries goods from a place to someone:
offered to a carrier, claimed from the open pool, or kept by the place's own fleet; then assigned to a driver,
picked up, on its way and delivered with the recipient's code, or failed. Every step is kept as a milestone in
tracking, where the driver also says where it is while it moves."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0.00")

MODES = ("road", "motorcycle", "bicycle", "foot", "rail", "air", "sea", "inland_water")

UNASSIGNED, OFFERED, ASSIGNED, PICKED_UP, IN_TRANSIT, DELIVERED, FAILED, CANCELLED = (
    "unassigned", "offered", "assigned", "picked_up", "in_transit", "delivered", "failed", "cancelled")
STATUSES = (UNASSIGNED, OFFERED, ASSIGNED, PICKED_UP, IN_TRANSIT, DELIVERED, FAILED, CANCELLED)
LIVE = (ASSIGNED, PICKED_UP, IN_TRANSIT)  # with a driver
OPEN = (UNASSIGNED, OFFERED, *LIVE)
DONE = (DELIVERED, FAILED, CANCELLED)
PROGRESS = {UNASSIGNED: 0, OFFERED: 0, ASSIGNED: 1, PICKED_UP: 2, IN_TRANSIT: 3, DELIVERED: 4}


@dataclass
class Carrier:
    """A place's delivery profile."""

    container_id: UUID
    name: str
    modes: list[str] = field(default_factory=list)
    description: str = ""
    phone: str = ""
    public: bool = False  # listed for shops to choose, and may claim shipments from the open pool
    active: bool = True
    updated_at: datetime | None = None

    @property
    def id(self) -> UUID:  # for paging
        return self.container_id


@dataclass
class Zone:
    """Where a carrier delivers and what it costs: regions, and optionally some districts in them."""

    id: UUID
    container_id: UUID
    name: str
    regions: list[str]
    districts: list[str] = field(default_factory=list)
    currency: str = "TZS"
    fee: Decimal = ZERO
    per_kg: Decimal = ZERO
    free_over: Decimal | None = None  # orders worth this much or more are delivered free
    eta_days: int | None = None
    active: bool = True
    surcharges: list[dict[str, Any]] = field(default_factory=list)  # optional ones are extras a parcel asks for


@dataclass
class Driver:
    id: UUID
    container_id: UUID
    person: UUID
    name: str
    phone: str = ""
    mode: str = "motorcycle"
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Vehicle:
    id: UUID
    container_id: UUID
    mode: str
    plate: str = ""
    capacity_kg: Decimal | None = None
    active: bool = True


@dataclass
class Shipment:
    id: UUID
    tracking_code: str
    shipper_id: UUID  # the place sending it
    status: str = UNASSIGNED
    carrier_id: UUID | None = None  # the place delivering it, once it has one
    offered_to: UUID | None = None
    driver_id: UUID | None = None
    vehicle_id: UUID | None = None
    source_type: str = ""  # what it is for, such as commerce.order
    source_id: str = ""
    reference: str = ""  # the shipper's own, such as an order number
    origin: dict[str, Any] = field(default_factory=dict)
    destination: dict[str, Any] = field(default_factory=dict)
    recipient: UUID | None = None
    recipient_name: str = ""
    recipient_phone: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)
    weight_grams: int = 0
    value: Decimal = ZERO
    currency: str = ""
    fee: Decimal = ZERO
    collect: Decimal = ZERO  # cash the driver takes from the recipient for the shop (cash on delivery)
    delivery_code: str = ""
    code_required: bool = True
    proof: dict[str, Any] = field(default_factory=dict)  # received by, note, file
    note: str = ""
    extras: list[str] = field(default_factory=list)  # optional surcharges charged, such as "Fragile"
    created_at: datetime | None = None
    updated_at: datetime | None = None
    delivered_at: datetime | None = None

