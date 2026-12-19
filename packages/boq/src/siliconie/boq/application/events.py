"""What boq tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("boq.version.frozen")
class VersionFrozen:
    version: UUID
    bill: UUID
    container: UUID
    number: int


@event("boq.measurement.finished")
class MeasurementFinished:
    """Work measured to date; ``value`` is its worth and ``previous`` what the measurement before came to."""

    measurement: UUID
    bill: UUID
    container: UUID
    offer: UUID | None
    number: int
    value: str
    previous: str
    currency: str


EVENTS = [VersionFrozen, MeasurementFinished]
