"""What academics tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("academics.period.changed")
class PeriodChanged:
    """A year or term was opened, closed or reopened."""

    period: UUID
    container: UUID
    status: str


@event("academics.class.changed")
class ClassChanged:
    """A class was made, changed or removed."""

    class_id: UUID
    container: UUID
    removed: bool


@event("academics.teacher.assigned")
class TeacherAssigned:
    """Someone was made a class's teacher, or a subject's teacher in a class. ``subject`` is none for the class
    teacher."""

    class_id: UUID
    container: UUID
    teacher: UUID
    subject: UUID | None
    by: UUID | None


EVENTS = [PeriodChanged, ClassChanged, TeacherAssigned]
