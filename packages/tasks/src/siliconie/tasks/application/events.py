"""What tasks tells other packages and its own listeners."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("tasks.assigned")
class Assigned:
    task: UUID
    container: UUID
    people: list[UUID]
    by: UUID | None


@event("tasks.changed")
class Changed:
    task: UUID
    container: UUID
    status: str
    by: UUID | None


@event("tasks.due")
class Due:
    """Due tomorrow and still open."""

    task: UUID
    container: UUID


EVENTS = [Assigned, Changed, Due]
