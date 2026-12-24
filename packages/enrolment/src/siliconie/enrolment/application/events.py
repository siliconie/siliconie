"""What enrolment tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("enrolment.student.added")
class StudentAdded:
    student: UUID
    container: UUID


@event("enrolment.enrolment.changed")
class EnrolmentChanged:
    """A student was enrolled, moved up a stage, suspended, withdrawn, graduated or transferred."""

    enrolment: UUID
    student: UUID
    container: UUID
    status: str
    stage: int


@event("enrolment.placed")
class Placed:
    """A student was put in a class, or moved to another."""

    placement: UUID
    student: UUID
    class_id: UUID
    container: UUID
    by: UUID | None


EVENTS = [StudentAdded, EnrolmentChanged, Placed]
