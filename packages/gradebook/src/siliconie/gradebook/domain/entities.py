"""Gradebook: a class sits assessments in its subjects (tests, exams, assignments), each out of some marks and
weighted; students get marks; a place's grading scale turns a percentage into a grade and points; and a report card
puts a student's subjects together, with their place in the class."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

KINDS = ("test", "exam", "assignment", "project", "practical", "other")
DRAFT, PUBLISHED = "draft", "published"


@dataclass
class Scale:
    """Grades by percentage, from the top: [{"from": 75, "grade": "A", "points": 1, "remark": "Excellent"}, ...]."""

    id: UUID
    container_id: UUID
    name: str
    bands: list[dict[str, str]] = field(default_factory=list)
    default: bool = False


@dataclass
class Assessment:
    id: UUID
    container_id: UUID
    class_id: UUID
    subject_id: UUID
    name: str
    kind: str = "test"
    out_of: Decimal = Decimal(100)
    weight: Decimal = Decimal(1)
    period_id: UUID | None = None  # the term it counts in, if any
    held_on: date | None = None
    status: str = DRAFT  # students and guardians see marks once published
    created_by: UUID | None = None
    created_at: datetime | None = None
    published_at: datetime | None = None


@dataclass
class Score:
    id: UUID
    assessment_id: UUID
    student_id: UUID
    marks: Decimal | None = None
    absent: bool = False
    comment: str = ""
    by: UUID | None = None
    at: datetime | None = None
