"""What events tells other packages and its own listeners."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("events.registered")
class Registered:
    registration: UUID
    event: UUID
    container: UUID
    person: UUID | None
    seats: int


@event("events.withdrawn")
class Withdrawn:
    registration: UUID
    event: UUID
    container: UUID
    person: UUID | None


@event("events.cancelled")
class Cancelled:
    event: UUID
    container: UUID


@event("events.moved")
class Moved:
    """Its time or place changed after it was published."""

    event: UUID
    container: UUID


@event("events.starting")
class Starting:
    """It starts in a day."""

    event: UUID
    container: UUID


EVENTS = [Registered, Withdrawn, Cancelled, Moved, Starting]
