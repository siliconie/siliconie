"""What activities tells other packages. Notes and outcomes are never in an event."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from siliconie.kernel import event


@event("activities.activity.created")
class ActivityCreated:
    activity: UUID
    container: UUID
    kind: str
    subject_type: str
    subject_id: str


@event("activities.activity.done")
class ActivityDone:
    activity: UUID
    container: UUID
    kind: str
    subject_type: str
    subject_id: str


@event("activities.activity.cancelled")
class ActivityCancelled:
    activity: UUID
    container: UUID


@event("activities.activity.due")
class ActivityDue:
    """Its reminder time came, and it is still open."""

    activity: UUID
    container: UUID
    owner: UUID | None
    due_at: datetime


EVENTS = [ActivityCreated, ActivityDone, ActivityCancelled, ActivityDue]
