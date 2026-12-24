"""What admissions tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("admissions.applied")
class Applied:
    application: UUID
    intake: UUID
    container: UUID


@event("admissions.decided")
class Decided:
    """An application was waitlisted, offered, rejected, accepted, declined, withdrawn or ran out."""

    application: UUID
    container: UUID
    status: str
    by: UUID | None


@event("admissions.admitted")
class Admitted:
    """An accepted applicant was admitted: a package that keeps students (enrolment) takes them in, reading the
    application through ``siliconie.admissions.interface.api``."""

    application: UUID
    intake: UUID
    container: UUID
    programme: UUID
    stage: int
    period: UUID
    by: UUID | None


EVENTS = [Applied, Decided, Admitted]
