"""What routing keeps. A trip belongs to a place: someone on its crew goes, maybe with one of its assets, and
stops in order. A stop picks something up, drops it off, or is a visit; it says what it is for (``subject_type``
and the ids, such as the shipments picked up there) and how far along it is. A trip is planned, then started
(by its first stop's progress, or by hand), and finished when every stop is done or skipped; or cancelled."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

PLANNED, STARTED, FINISHED, CANCELLED = "planned", "started", "finished", "cancelled"
OVER = (FINISHED, CANCELLED)
PICKUP, DROPOFF, VISIT = "pickup", "dropoff", "visit"
KINDS = (PICKUP, DROPOFF, VISIT)
PENDING, ARRIVED, DONE, SKIPPED = "pending", "arrived", "done", "skipped"
SETTLED = (DONE, SKIPPED)


@dataclass
class Stop:
    id: UUID
    trip_id: UUID
    position: int
    kind: str
    address: dict[str, Any]
    subject_type: str = ""
    subject_ids: list[str] = field(default_factory=list)
    note: str = ""
    status: str = PENDING
    reason: str = ""
    arrived_at: datetime | None = None
    done_at: datetime | None = None


@dataclass
class Trip:
    id: UUID
    container_id: UUID
    name: str = ""
    crew_id: UUID | None = None
    asset_id: UUID | None = None
    status: str = PLANNED
    planned_for: datetime | None = None
    distance_km: float | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    stops: list[Stop] = field(default_factory=list)
