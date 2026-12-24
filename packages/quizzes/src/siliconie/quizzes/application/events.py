"""What quizzes tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("quizzes.finished")
class Finished:
    """An attempt is fully marked: what the person scored."""

    attempt: UUID
    quiz: UUID
    container: UUID
    person: UUID
    percent: str | None  # "80.0", or none for a survey
    passed: bool | None


EVENTS = [Finished]
