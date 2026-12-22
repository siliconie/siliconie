"""What compensation tells other packages. Amounts stay out: events reach places pay should not."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("compensation.proposed")
class Proposed:
    change: UUID
    person: UUID
    container: UUID


@event("compensation.decided")
class Decided:
    """Applied or declined."""

    change: UUID
    person: UUID
    container: UUID
    status: str
    proposed_by: UUID | None


@event("compensation.benefit.started")
class BenefitStarted:
    benefit: UUID
    person: UUID
    container: UUID


EVENTS = [Proposed, Decided, BenefitStarted]
