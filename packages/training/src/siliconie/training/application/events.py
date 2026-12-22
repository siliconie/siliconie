"""What training tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("training.enrolled")
class Enrolled:
    enrolment: UUID
    course: UUID
    person: UUID
    container: UUID


@event("training.requested")
class Requested:
    enrolment: UUID
    person: UUID
    container: UUID
    manager: UUID | None


@event("training.decided")
class Decided:
    enrolment: UUID
    person: UUID
    container: UUID
    status: str  # enrolled or declined


@event("training.finished")
class Finished:
    """Completed or failed: with a certificate, when one was kept."""

    enrolment: UUID
    course: UUID
    person: UUID
    container: UUID
    status: str
    certificate: UUID | None


@event("training.due")
class Due:
    enrolment: UUID
    person: UUID
    container: UUID


EVENTS = [Enrolled, Requested, Decided, Finished, Due]
