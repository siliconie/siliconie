"""What prescribing tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("prescribing.issued")
class Issued:
    prescription: UUID
    container: UUID
    patient: UUID


@event("prescribing.dispensed")
class Dispensed:
    """Some or all of a prescription was handed out: ``complete`` when nothing is left."""

    prescription: UUID
    container: UUID
    patient: UUID
    complete: bool


EVENTS = [Issued, Dispensed]
