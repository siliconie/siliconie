"""What tours tell other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("tours.booking.requested")
class Requested:
    booking: UUID
    container: UUID
    reference: str
    tour_title: str


@event("tours.booking.changed")
class Changed:
    booking: UUID
    container: UUID
    person: UUID
    reference: str
    tour_title: str
    status: str
    note: str


@event("tours.departure.cancelled")
class DepartureCancelled:
    departure: UUID
    container: UUID
    tour_title: str
    starts_on: str
    people: list[UUID]


@event("tours.departure.soon")
class DepartureSoon:
    departure: UUID
    container: UUID
    tour_title: str
    starts_on: str
    people: list[UUID]


EVENTS = [Requested, Changed, DepartureCancelled, DepartureSoon]
