"""Admissions: an intake is a round a place opens for a stage of a programme, starting in a year or term, with a
number of places. People apply, for themselves or a child; the place reviews, waitlists, offers or rejects; an
offer is accepted or declined (or runs out); and an accepted applicant is admitted."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

DRAFT, OPEN, CLOSED = "draft", "open", "closed"
INTAKE_STATUSES = (DRAFT, OPEN, CLOSED)

SUBMITTED, REVIEWING, WAITLISTED, OFFERED = "submitted", "reviewing", "waitlisted", "offered"
ACCEPTED, ADMITTED = "accepted", "admitted"
DECLINED, REJECTED, WITHDRAWN, EXPIRED = "declined", "rejected", "withdrawn", "expired"
STATUSES = (SUBMITTED, REVIEWING, WAITLISTED, OFFERED, ACCEPTED, ADMITTED, DECLINED, REJECTED, WITHDRAWN, EXPIRED)
UNDECIDED = (SUBMITTED, REVIEWING, WAITLISTED)
LIVE = (*UNDECIDED, OFFERED, ACCEPTED)  # still going
HOLDING = (OFFERED, ACCEPTED, ADMITTED)  # taking up a place

SEXES = ("female", "male", "")


@dataclass
class Intake:
    id: UUID
    container_id: UUID
    name: str
    programme_id: UUID
    stage: int
    period_id: UUID  # the year or term it starts in
    opens_on: date | None = None
    closes_on: date | None = None
    seats: int | None = None
    requirements: str = ""
    status: str = DRAFT
    created_at: datetime | None = None


@dataclass
class Application:
    id: UUID
    container_id: UUID
    intake_id: UUID
    number: str
    name: str  # the one who would study
    applied_by: UUID  # who sent it: the applicant, or a parent or guardian
    person_id: UUID | None = None  # the applicant's own account, when they applied for themselves
    date_of_birth: date | None = None
    sex: str = ""
    email: str = ""
    phone: str = ""
    previous_school: str = ""
    guardian_name: str = ""
    guardian_relation: str = ""
    guardian_phone: str = ""
    guardian_email: str = ""
    statement: str = ""  # what they wrote
    status: str = SUBMITTED
    score: Decimal | None = None
    note: str = ""  # the place's own, never shown to the applicant
    reason: str = ""  # given to the applicant with a rejection
    offer_expires_on: date | None = None
    reviewed_by: UUID | None = None
    submitted_at: datetime | None = None
    changed_at: datetime | None = None
    decided_at: datetime | None = None
