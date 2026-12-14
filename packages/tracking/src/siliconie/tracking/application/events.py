"""What tracking tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("tracking.milestone.recorded")
class MilestoneRecorded:
    subject_type: str
    subject_id: str
    place: UUID
    code: str


ALL = [MilestoneRecorded]
