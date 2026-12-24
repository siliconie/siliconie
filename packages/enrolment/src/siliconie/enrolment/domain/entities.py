"""Enrolment: a student is a place's record of someone it teaches (who may have no account), with guardians to
reach. A student is enrolled in a programme at a stage, and sits in one class of that stage each year or term."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

ACTIVE, SUSPENDED, WITHDRAWN, GRADUATED, TRANSFERRED = "active", "suspended", "withdrawn", "graduated", "transferred"
ENROLMENT_STATUSES = (ACTIVE, SUSPENDED, WITHDRAWN, GRADUATED, TRANSFERRED)
ENDED = (WITHDRAWN, GRADUATED, TRANSFERRED)

SITTING, MOVED, LEFT = "sitting", "moved", "left"
SEXES = ("female", "male", "")


@dataclass
class Student:
    id: UUID
    container_id: UUID
    number: str
    name: str
    date_of_birth: date | None = None
    sex: str = ""
    person_id: UUID | None = None  # their own account, if they have one
    email: str = ""
    phone: str = ""
    notes: str = ""
    active: bool = True
    application_id: UUID | None = None  # the admission they came from
    joined_on: date | None = None
    left_on: date | None = None
    created_at: datetime | None = None


@dataclass
class Guardian:
    id: UUID
    student_id: UUID
    name: str
    relation: str = ""
    phone: str = ""
    email: str = ""
    person_id: UUID | None = None  # their account: they see the student's classes
    primary: bool = False
    position: int = 0


@dataclass
class Enrolment:
    id: UUID
    container_id: UUID
    student_id: UUID
    programme_id: UUID
    stage: int
    period_id: UUID  # the year or term it started in
    status: str = ACTIVE
    reason: str = ""
    started_on: date | None = None
    ended_on: date | None = None


@dataclass
class Placement:
    """A student in a class for its year or term."""

    id: UUID
    container_id: UUID
    student_id: UUID
    enrolment_id: UUID
    class_id: UUID
    period_id: UUID
    status: str = SITTING
    placed_on: date | None = None
    ended_on: date | None = None
