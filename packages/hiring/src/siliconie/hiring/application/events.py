"""What hiring tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("hiring.applied")
class Applied:
    application: UUID
    opening: UUID
    container: UUID
    manager: UUID | None  # the opening's hiring manager


@event("hiring.moved")
class Moved:
    """An application changed stage, or ended: hired, rejected or withdrawn."""

    application: UUID
    container: UUID
    stage: str
    status: str


@event("hiring.interview.scheduled")
class Scheduled:
    interview: UUID
    container: UUID
    interviewers: list[str]


@event("hiring.offer.sent")
class OfferSent:
    offer: UUID
    container: UUID
    person: UUID | None  # the candidate, when they have an account


@event("hiring.hired")
class Hired:
    application: UUID
    opening: UUID
    container: UUID
    person: UUID | None


EVENTS = [Applied, Moved, Scheduled, OfferSent, Hired]
