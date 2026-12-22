"""What leave tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("leave.requested")
class Requested:
    request: UUID
    person: UUID
    container: UUID
    approver: UUID | None  # the manager who decides, when one does
    via: str


@event("leave.decided")
class Decided:
    request: UUID
    person: UUID
    container: UUID
    status: str  # approved, rejected or cancelled
    by: UUID | None


EVENTS = [Requested, Decided]
