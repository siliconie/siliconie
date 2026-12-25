"""What kitchen tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("kitchen.order.ready")
class Ready:
    order: UUID
    container: UUID
    number: int
    label: str
    taken_by: UUID | None


@event("kitchen.order.served")
class Served:
    order: UUID
    container: UUID
    number: int
    total: str


EVENTS = [Ready, Served]
