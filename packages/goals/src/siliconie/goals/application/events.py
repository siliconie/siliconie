"""What goals tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("goals.changed")
class Changed:
    """A goal was set, agreed, closed or reopened."""

    goal: UUID
    person: UUID | None
    container: UUID
    status: str
    by: UUID | None


@event("goals.proposed")
class Proposed:
    goal: UUID
    person: UUID
    container: UUID
    approver: UUID | None


@event("goals.returned")
class Returned:
    goal: UUID
    person: UUID
    container: UUID
    note: str


EVENTS = [Changed, Proposed, Returned]
