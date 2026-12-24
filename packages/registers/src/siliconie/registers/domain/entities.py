"""Registers: a class's register is taken for a day, or for one subject's lesson that day; it marks each student
who sits in the class present, absent, late or excused."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

PRESENT, ABSENT, LATE, EXCUSED = "present", "absent", "late", "excused"
MARKS = (PRESENT, ABSENT, LATE, EXCUSED)
THERE = (PRESENT, LATE)


@dataclass
class Register:
    id: UUID
    container_id: UUID
    class_id: UUID
    day: date
    subject_id: UUID | None = None  # none: the day's register, taken by the class teacher
    taken_by: UUID | None = None
    taken_at: datetime | None = None
    changed_at: datetime | None = None


@dataclass
class Mark:
    id: UUID
    register_id: UUID
    student_id: UUID
    status: str = PRESENT
    minutes_late: int | None = None
    note: str = ""
    told: bool = False  # guardians were told of the absence
