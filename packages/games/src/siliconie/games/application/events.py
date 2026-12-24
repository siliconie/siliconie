"""What games tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("games.finished")
class Finished:
    run: UUID
    game: UUID
    container: UUID
    person: UUID
    score: int
    correct: int
    total: int
    status: str  # finished, or out of lives


EVENTS = [Finished]
