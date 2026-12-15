"""What schedules keeps. A timetable is a service a place runs (``service``, such as ``freight.sea``) from an
origin to a destination, on some weekdays at some times in its time zone, taking so long, and able to carry so
much (``capacity``: ``kg``, ``m3``, ``seats``; a measure left out is not limited). Each run is a departure, made
when someone asks for its dates, or added by hand. Packages hold part of a departure's capacity for their
bookings, and let it go."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

MEASURES = ("kg", "m3", "seats")
SCHEDULED, CANCELLED, DEPARTED = "scheduled", "cancelled", "departed"


@dataclass
class Timetable:
    id: UUID
    container_id: UUID
    service: str
    name: str
    origin: dict[str, Any]
    destination: dict[str, Any]
    weekdays: list[int]
    times: list[str]
    time_zone: str = "Africa/Dar_es_Salaam"
    minutes: int = 0  # how long a run takes
    capacity: dict[str, Decimal] = field(default_factory=dict)
    asset_id: UUID | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    public: bool = False
    active: bool = True
    updated_at: datetime | None = None


@dataclass
class Departure:
    id: UUID
    container_id: UUID
    service: str
    origin: dict[str, Any]
    destination: dict[str, Any]
    departs_at: datetime
    arrives_at: datetime
    capacity: dict[str, Decimal] = field(default_factory=dict)
    held: dict[str, Decimal] = field(default_factory=dict)
    timetable_id: UUID | None = None
    asset_id: UUID | None = None
    public: bool = False
    status: str = SCHEDULED
    note: str = ""
    time_zone: str = "Africa/Dar_es_Salaam"  # whose days it leaves on


@dataclass
class Hold:
    id: UUID
    departure_id: UUID
    amounts: dict[str, Decimal]
    holder_type: str
    holder_id: str
    created_at: datetime | None = None
