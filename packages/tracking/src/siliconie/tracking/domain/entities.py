"""What tracking keeps. A milestone is a step something reached (picked up, arrived, delivered), recorded by the
package that owns it and never changed. A position is where it was at a moment, reported by someone allowed to,
such as the driver carrying it. Both name their subject by type and id, and belong to the subject's place."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Milestone:
    id: UUID
    subject_type: str
    subject_id: str
    container_id: UUID
    code: str
    note: str = ""
    by: UUID | None = None
    at: datetime | None = None
    lat: float | None = None
    lng: float | None = None


@dataclass
class Position:
    id: UUID
    subject_type: str
    subject_id: str
    container_id: UUID
    lat: float
    lng: float
    by: UUID | None = None
    accuracy_m: float | None = None
    at: datetime | None = None
