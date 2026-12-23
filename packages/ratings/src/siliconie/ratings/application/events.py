"""What ratings tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("ratings.rating.saved")
class Saved:
    rating: UUID
    container: UUID
    type: str
    subject: str
    person: UUID


@event("ratings.rating.replied")
class Replied:
    rating: UUID
    container: UUID
    person: UUID


EVENTS = [Saved, Replied]
