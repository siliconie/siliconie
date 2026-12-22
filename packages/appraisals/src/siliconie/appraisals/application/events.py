"""What appraisals tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("appraisals.review.asked")
class Asked:
    """Someone is asked to write a review."""

    review: UUID
    reviewer: UUID
    person: UUID
    container: UUID
    kind: str


@event("appraisals.review.submitted")
class Submitted:
    review: UUID
    reviewer: UUID | None
    person: UUID
    container: UUID
    kind: str


@event("appraisals.feedback.given")
class Given:
    feedback: UUID
    to: UUID
    container: UUID


@event("appraisals.plan.started")
class PlanStarted:
    plan: UUID
    person: UUID
    container: UUID


@event("appraisals.cycle.due")
class Due:
    """A cycle is due soon and this reviewer has reviews still to write."""

    cycle: UUID
    reviewer: UUID
    container: UUID


EVENTS = [Asked, Submitted, Given, PlanStarted, Due]
