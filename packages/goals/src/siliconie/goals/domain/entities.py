"""Goals: something a person or a place sets out to do by a day, maybe under a bigger goal, measured by key
results, and checked in on as it goes."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

DRAFT, PROPOSED, ACTIVE, DONE, MISSED, DROPPED = "draft", "proposed", "active", "done", "missed", "dropped"
STATUSES = (DRAFT, PROPOSED, ACTIVE, DONE, MISSED, DROPPED)
OPEN = (DRAFT, PROPOSED, ACTIVE)
CLOSED = (DONE, MISSED, DROPPED)

PRIVATE, PLACE = "private", "place"  # private: the person, their manager and HR; place: every member
VISIBILITIES = (PRIVATE, PLACE)

NUMBER, DONE_OR_NOT = "number", "done"
MEASURE_KINDS = (NUMBER, DONE_OR_NOT)

ON_TRACK, AT_RISK, OFF_TRACK = "on_track", "at_risk", "off_track"
CONFIDENCES = (ON_TRACK, AT_RISK, OFF_TRACK)


@dataclass
class Goal:
    id: UUID
    container_id: UUID
    title: str
    person_id: UUID | None = None  # whose goal; none: the place's own
    parent_id: UUID | None = None  # a goal here or in a place above that this one serves
    description: str = ""
    start_on: date | None = None
    due_on: date | None = None
    status: str = DRAFT
    visibility: str = PRIVATE
    weight: Decimal = Decimal(1)  # how much it counts toward its parent
    progress: Decimal = Decimal(0)  # 0 to 100
    manual: bool = False  # progress is set by hand, not from measures or goals under it
    confidence: str = ""
    agreed_by: UUID | None = None
    agreed_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass
class Measure:
    id: UUID
    goal_id: UUID
    title: str
    kind: str = NUMBER
    start: Decimal = Decimal(0)
    target: Decimal = Decimal(1)
    current: Decimal = Decimal(0)
    unit: str = ""
    weight: Decimal = Decimal(1)
    position: int = 0


@dataclass
class Checkin:
    id: UUID
    goal_id: UUID
    by: UUID | None
    at: datetime
    progress: Decimal
    confidence: str = ""
    note: str = ""
    values: list[dict[str, str]] = field(default_factory=list)  # [{"measure", "value"}] as they were set
