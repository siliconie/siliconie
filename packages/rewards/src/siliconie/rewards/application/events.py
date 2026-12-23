"""What rewards tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("rewards.points.changed")
class Changed:
    entry: UUID
    container: UUID
    person: UUID
    kind: str
    amount: int


@event("rewards.redemption.given")
class Given:
    redemption: UUID
    container: UUID
    person: UUID


EVENTS = [Changed, Given]
