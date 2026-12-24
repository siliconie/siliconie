"""What achievements tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("achievements.earned")
class BadgeEarned:
    badge: UUID
    person: UUID
    container: UUID
    name: str


@event("achievements.levelled")
class LevelledUp:
    person: UUID
    container: UUID
    level: int


EVENTS = [BadgeEarned, LevelledUp]
