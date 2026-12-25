"""What lots tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("lots.recalled")
class Recalled:
    """A lot was recalled, with every lot made from it."""

    lot: UUID
    container: UUID
    code: str
    product: str
    reason: str
    lots: list[UUID]
    by: UUID | None


EVENTS = [Recalled]
