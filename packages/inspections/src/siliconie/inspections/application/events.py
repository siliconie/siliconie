"""What inspections tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("inspections.submitted")
class Submitted:
    inspection: UUID
    container: UUID
    passed: bool
    critical_failed: int


@event("inspections.action_assigned")
class Assigned:
    action: UUID
    container: UUID
    owner: UUID


@event("inspections.action_done")
class Done:
    action: UUID
    container: UUID


EVENTS = [Submitted, Assigned, Done]
