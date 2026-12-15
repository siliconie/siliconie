"""What routing tells other packages, once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("routing.stop.recorded")
class StopRecorded:
    """A stop moved on: arrived, done or skipped. Packages whose subjects it lists may act on it."""

    trip: UUID
    stop: UUID
    place: UUID
    kind: str
    status: str
    subject_type: str
    subject_ids: list[str]


@event("routing.trip.finished")
class TripFinished:
    trip: UUID
    place: UUID


EVENTS = [StopRecorded, TripFinished]
