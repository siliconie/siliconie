"""What attendance tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("attendance.checked_in")
class CheckedIn:
    day: UUID
    person: UUID
    container: UUID
    late_minutes: int


@event("attendance.asked")
class Asked:
    """Overtime was asked for, or a timesheet sent: ``what`` is overtime or sheet."""

    what: str
    id: UUID
    person: UUID
    container: UUID
    approver: UUID | None


@event("attendance.decided")
class Decided:
    what: str  # overtime or sheet
    id: UUID
    person: UUID
    container: UUID
    status: str
    by: UUID | None


EVENTS = [CheckedIn, Asked, Decided]
