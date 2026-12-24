"""What courses tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("courses.lesson.done")
class LessonDone:
    lesson: UUID
    course: UUID
    container: UUID
    person: UUID


@event("courses.completed")
class Completed:
    """Every lesson is done: a certificate may follow."""

    course: UUID
    container: UUID
    person: UUID
    title: str


EVENTS = [LessonDone, Completed]
