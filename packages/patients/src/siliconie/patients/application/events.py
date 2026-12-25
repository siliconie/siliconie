"""What patients tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("patients.registered")
class Registered:
    patient: UUID
    container: UUID


@event("patients.linked")
class Linked:
    """A patient's record was linked to their own account: they can see it now."""

    patient: UUID
    container: UUID
    person: UUID


EVENTS = [Registered, Linked]
