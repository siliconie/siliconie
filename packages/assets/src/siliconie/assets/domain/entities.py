"""What assets keeps. An asset is something a place uses to work: a vehicle, a vessel, an aircraft or a machine
(or a kind another package adds). It has a name, what identifies it (a plate, a registration, a serial), how it
moves, how much it carries, and a state: available, in use, in maintenance, or retired for good."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ASSET = "assets.asset"
VEHICLE, VESSEL, AIRCRAFT, MACHINE = "assets.vehicle", "assets.vessel", "assets.aircraft", "assets.machine"
MODES = {  # how each built-in kind moves; kinds other packages add may say anything
    VEHICLE: ("road", "motorcycle", "bicycle", "rail"),
    VESSEL: ("sea", "inland_water"),
    AIRCRAFT: ("air",),
    MACHINE: ("",),
}
AVAILABLE, IN_USE, MAINTENANCE, RETIRED = "available", "in_use", "maintenance", "retired"
STATUSES = (AVAILABLE, IN_USE, MAINTENANCE, RETIRED)


@dataclass
class Asset:
    id: UUID
    container_id: UUID
    kind: str
    name: str
    identifier: str = ""
    mode: str = ""
    capacity_kg: Decimal | None = None
    capacity_m3: Decimal | None = None
    seats: int | None = None
    status: str = AVAILABLE
    notes: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.status != RETIRED
