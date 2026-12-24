"""What projects tells other packages and its own listeners."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("projects.member.added")
class Added:
    project: UUID
    container: UUID
    person: UUID
    role: str
    by: UUID | None


@event("projects.status.changed")
class StatusChanged:
    project: UUID
    container: UUID
    status: str
    by: UUID | None


@event("projects.milestone.reached")
class Reached:
    milestone: UUID
    project: UUID
    container: UUID


@event("projects.risk.raised")
class Raised:
    risk: UUID
    project: UUID
    container: UUID
    kind: str


EVENTS = [Added, StatusChanged, Reached, Raised]
