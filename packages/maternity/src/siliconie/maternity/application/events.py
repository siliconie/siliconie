"""What maternity tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("maternity.delivered")
class Delivered:
    """A mother gave birth: ``babies`` are the newborns' patient records."""

    pregnancy: UUID
    container: UUID
    patient: UUID
    babies: list[UUID]


EVENTS = [Delivered]
