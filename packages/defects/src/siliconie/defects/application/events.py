"""What defects tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("defects.assigned")
class Assigned:
    defect: UUID
    container: UUID
    to: UUID


@event("defects.fixed")
class Fixed:
    defect: UUID
    container: UUID


@event("defects.closed")
class Closed:
    defect: UUID
    container: UUID
    raised_by: UUID | None


@event("defects.disputed")
class Disputed:
    defect: UUID
    container: UUID


EVENTS = [Assigned, Fixed, Closed, Disputed]
