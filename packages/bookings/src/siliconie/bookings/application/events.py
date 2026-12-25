"""What bookings tells other packages."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from siliconie.kernel import event


@event("bookings.confirmed")
class Confirmed:
    booking: UUID
    container: UUID
    person: UUID | None
    service: str
    starts_at: datetime
    when: str  # the local day and time, such as 2026-12-28 10:30


@event("bookings.declined")
class Declined:
    booking: UUID
    container: UUID
    person: UUID | None
    service: str
    starts_at: datetime
    when: str  # the local day and time, such as 2026-12-28 10:30


@event("bookings.cancelled")
class Cancelled:
    """Called off by staff, or by the person (``by_person``)."""

    booking: UUID
    container: UUID
    person: UUID | None
    service: str
    starts_at: datetime
    when: str  # the local day and time, such as 2026-12-28 10:30
    by_person: bool


@event("bookings.reminder")
class Reminder:
    booking: UUID
    container: UUID
    person: UUID | None
    service: str
    starts_at: datetime
    when: str  # the local day and time, such as 2026-12-28 10:30


@event("bookings.done")
class Done:
    booking: UUID
    container: UUID
    person: UUID | None
    no_show: bool


EVENTS = [Confirmed, Declined, Cancelled, Reminder, Done]
