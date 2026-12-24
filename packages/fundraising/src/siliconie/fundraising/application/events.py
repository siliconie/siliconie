"""What fundraising tells other packages and its own listeners."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("fundraising.gift.received")
class Received:
    gift: UUID
    campaign: UUID
    container: UUID
    person: UUID | None


@event("fundraising.goal.reached")
class GoalReached:
    campaign: UUID
    container: UUID


@event("fundraising.update.posted")
class Posted:
    update: UUID
    campaign: UUID
    container: UUID


@event("fundraising.milestone.spent")
class Spent:
    milestone: UUID
    campaign: UUID
    container: UUID


@event("fundraising.closed")
class Closed:
    campaign: UUID
    container: UUID


EVENTS = [Received, GoalReached, Posted, Spent, Closed]
