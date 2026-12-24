"""What leagues tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("leagues.entered")
class Entered:
    entry: UUID
    league: UUID
    container: UUID
    person: UUID


@event("leagues.placed")
class Placed:
    """Someone's place when a league was settled, and their prize if one was set for it."""

    league: UUID
    container: UUID
    person: UUID
    title: str
    place: int
    prize: str
    xp: int


@event("leagues.cancelled")
class Cancelled:
    league: UUID
    container: UUID
    person: UUID
    title: str


EVENTS = [Entered, Placed, Cancelled]
