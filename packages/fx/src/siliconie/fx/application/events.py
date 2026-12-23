"""What fx tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("fx.rate.recorded")
class Recorded:
    rate: UUID
    container: UUID | None
    base: str
    quote: str


EVENTS = [Recorded]
