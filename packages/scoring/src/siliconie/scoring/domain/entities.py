"""What scoring keeps: sheets with their criteria, entries, and scorers with their scores."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

DRAFT, OPEN, CLOSED, CANCELLED = "draft", "open", "closed", "cancelled"
STATUSES = (DRAFT, OPEN, CLOSED, CANCELLED)

SCORED, LOWEST, HIGHEST = "scored", "lowest", "highest"
KINDS = (SCORED, LOWEST, HIGHEST)

SCORING, SUBMITTED, ASIDE, REMOVED = "scoring", "submitted", "stepped_aside", "removed"

MAX_CRITERIA, MAX_ENTRIES, MAX_SCORERS = 30, 2000, 50


@dataclass
class Criterion:
    key: str
    title: str
    weight: Decimal
    kind: str = SCORED
    guide: str = ""  # what earns many points and what few
    max: Decimal = Decimal("10")  # for a scored one
    pass_mark: Decimal | None = None  # the least average, in points, for a scored one


@dataclass
class Sheet:
    id: UUID
    container_id: UUID
    title: str
    criteria: list[Criterion] = field(default_factory=list)
    needed: int = 1  # how many people must hand in their scores
    pass_mark: Decimal | None = None  # the least percentage of the scored weights
    tie_break: str = ""  # the criterion whose points order equal totals; empty to share the rank
    subject_type: str = ""  # the record of another package it is for; only that package changes it
    subject_id: str = ""
    status: str = DRAFT
    results: list[dict[str, Any]] = field(default_factory=list)  # kept when it closes
    reason: str = ""  # why it was cancelled
    created_by: UUID | None = None
    created_at: datetime | None = None
    opened_at: datetime | None = None
    finished_at: datetime | None = None

    @property
    def scored(self) -> list[Criterion]:
        return [c for c in self.criteria if c.kind == SCORED]

    @property
    def measured(self) -> list[Criterion]:
        return [c for c in self.criteria if c.kind != SCORED]


@dataclass
class Entry:
    id: UUID
    sheet_id: UUID
    label: str
    subject_id: str = ""  # the caller's own id for it, such as a bid's
    values: dict[str, Decimal] = field(default_factory=dict)  # measured criterion -> value
    position: int = 0
    excluded: str = ""  # why it is out; empty while it is in


@dataclass
class Mark:
    points: Decimal
    comment: str = ""


@dataclass
class Scorer:
    id: UUID
    sheet_id: UUID
    container_id: UUID
    person_id: UUID
    status: str = SCORING
    marks: dict[UUID, dict[str, Mark]] = field(default_factory=dict)  # entry -> criterion -> mark
    reason: str = ""  # why they stepped aside or were taken off
    submitted_at: datetime | None = None

    @property
    def counts(self) -> bool:
        return self.status in (SCORING, SUBMITTED)
