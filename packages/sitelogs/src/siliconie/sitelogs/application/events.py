"""What sitelogs tells other packages."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from siliconie.kernel import event


@event("sitelogs.signed")
class Signed:
    log: UUID
    site: UUID
    container: UUID
    day: date


@event("sitelogs.returned")
class Returned:
    """The countersigner sent a log back to be corrected."""

    log: UUID
    site: UUID
    container: UUID
    to: UUID


EVENTS = [Signed, Returned]
