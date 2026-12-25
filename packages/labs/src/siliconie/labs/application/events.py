"""What labs tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("labs.released")
class Released:
    """Results were checked and released: ``critical`` when any is beyond the critical range."""

    order: UUID
    container: UUID
    patient: UUID
    ordered_by: UUID
    critical: bool


EVENTS = [Released]
