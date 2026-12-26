"""What wards tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("wards.admitted")
class Admitted:
    """A patient was admitted to a bed from a visit."""

    admission: UUID
    container: UUID
    patient: UUID
    visit: UUID


@event("wards.discharged")
class Discharged:
    """A patient left the ward: ``outcome`` is home, referred, died or left."""

    admission: UUID
    container: UUID
    patient: UUID
    visit: UUID
    outcome: str


EVENTS = [Admitted, Discharged]
