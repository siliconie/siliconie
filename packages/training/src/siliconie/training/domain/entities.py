"""Training: a place's courses, sessions that run them, and people's enrolments, from a request to completed (with a
certificate and skills) or failed."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

MODES = ("in_person", "online", "self_paced", "blended")
ACTIVE, RETIRED = "active", "retired"

SCHEDULED, HELD, CANCELLED = "scheduled", "held", "cancelled"
SESSION_STATUSES = (SCHEDULED, HELD, CANCELLED)

REQUESTED, ENROLLED, COMPLETED, FAILED, WITHDRAWN, DECLINED = (
    "requested", "enrolled", "completed", "failed", "withdrawn", "declined")
ENROLMENT_STATUSES = (REQUESTED, ENROLLED, COMPLETED, FAILED, WITHDRAWN, DECLINED)
GOING = (REQUESTED, ENROLLED)
DONE = (COMPLETED, FAILED)


@dataclass
class Course:
    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    provider: str = ""
    mode: str = "in_person"
    hours: Decimal | None = None
    cost: Decimal | None = None
    currency: str = ""
    pass_mark: Decimal | None = None  # out of 100; none: completing it is passing
    skills: list[dict[str, Any]] = field(default_factory=list)  # [{"skill", "level"}] held once passed
    certificate: dict[str, Any] = field(default_factory=dict)  # {"title", "kind", "valid_months"} once passed
    open_to_requests: bool = True  # members may ask to join
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Session:
    id: UUID
    container_id: UUID
    course_id: UUID
    starts_at: datetime
    ends_at: datetime
    where: str = ""
    trainer: str = ""
    seats: int | None = None
    status: str = SCHEDULED
    note: str = ""


@dataclass
class Enrolment:
    id: UUID
    container_id: UUID
    course_id: UUID
    person_id: UUID
    status: str
    session_id: UUID | None = None
    due_on: date | None = None  # when it must be done by, as for required training
    reason: str = ""  # why they asked, or why it was declined or withdrawn
    added_by: UUID | None = None
    score: Decimal | None = None
    completed_at: datetime | None = None
    certificate_id: UUID | None = None
    rating: int | None = None  # the trainee's, 1 to 5
    comment: str = ""
    created_at: datetime | None = None
    decided_by: UUID | None = None
