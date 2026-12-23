"""What ballots tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("ballots.opened")
class Opened:
    ballot: UUID
    container: UUID


@event("ballots.closed")
class Closed:
    ballot: UUID
    container: UUID
    quorum_met: bool


@event("ballots.cancelled")
class Cancelled:
    ballot: UUID
    container: UUID


@event("ballots.closing")
class Closing:
    """It closes in a day: these have not voted yet."""

    ballot: UUID
    container: UUID
    waiting: list[UUID]


EVENTS = [Opened, Closed, Cancelled, Closing]
