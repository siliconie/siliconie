"""What visits tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("visits.started")
class Started:
    visit: UUID
    container: UUID
    patient: UUID


@event("visits.closed")
class Closed:
    """A visit ended: ``outcome`` is home, referred, admitted, died or left."""

    visit: UUID
    container: UUID
    patient: UUID
    outcome: str


EVENTS = [Started, Closed]
