"""Academics: the shape of a place that teaches. A year holds terms; a programme (a course of study, such as
O-Level or a Diploma in Nursing) runs over stages (Form 1 to Form 4, Year 1 to Year 3) and its curriculum says
which subjects each stage takes. A class is one group of a stage in a year or term (Form 1 A), and each of its
subjects has a teacher."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

YEAR, TERM = "year", "term"
KINDS = (YEAR, TERM)

PLANNED, OPEN, CLOSED = "planned", "open", "closed"
PERIOD_STATUSES = (PLANNED, OPEN, CLOSED)


@dataclass
class Period:
    id: UUID
    container_id: UUID
    name: str
    kind: str
    start_on: date
    end_on: date
    parent_id: UUID | None = None  # a term's year
    status: str = PLANNED
    created_at: datetime | None = None


@dataclass
class Programme:
    id: UUID
    container_id: UUID
    code: str
    name: str
    description: str = ""
    level: str = ""  # primary, secondary, certificate, diploma, degree...: as the place says it
    stages: int = 1  # how many stages it runs over
    stage_label: str = "Year"  # what a stage is called: Form, Standard, Year, Level
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Subject:
    id: UUID
    container_id: UUID
    code: str
    name: str
    description: str = ""
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Entry:
    """A subject a programme's stage takes."""

    id: UUID
    programme_id: UUID
    subject_id: UUID
    stage: int
    required: bool = True
    credits: Decimal | None = None
    prerequisites: list[str] = field(default_factory=list)  # subjects to have passed first
    position: int = 0


@dataclass
class ClassGroup:
    id: UUID
    container_id: UUID
    period_id: UUID
    programme_id: UUID
    stage: int
    name: str  # Form 1 A
    label: str = ""  # A, Blue, Morning
    teacher_id: UUID | None = None  # the class teacher
    capacity: int | None = None
    room: str = ""
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Teaching:
    """A subject a class takes, and who teaches it."""

    id: UUID
    class_id: UUID
    subject_id: UUID
    teacher_id: UUID | None = None
    hours: Decimal | None = None  # a week
    position: int = 0
