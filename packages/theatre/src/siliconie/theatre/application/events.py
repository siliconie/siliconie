"""What theatre tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("theatre.finished")
class Finished:
    """An operation was finished and its record written."""

    operation: UUID
    container: UUID
    patient: UUID
    visit: UUID


EVENTS = [Finished]
