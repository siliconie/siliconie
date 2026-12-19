"""What approvals tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("approvals.flow.changed")
class FlowChanged:
    container: UUID
    subject_type: str
    by: UUID | None


@event("approvals.request.waiting")
class RequestWaiting:
    """It waits at a step: when it was asked, and at every step after."""

    request: UUID
    container: UUID
    subject_type: str
    subject_id: str
    step: int


@event("approvals.request.finished")
class RequestFinished:
    """Approved, rejected or withdrawn. The owning package was already told through its ``Subject``."""

    request: UUID
    container: UUID
    subject_type: str
    subject_id: str
    status: str
    asked_by: UUID | None


EVENTS = [FlowChanged, RequestWaiting, RequestFinished]
