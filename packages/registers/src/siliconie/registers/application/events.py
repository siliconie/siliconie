"""What registers tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("registers.taken")
class Taken:
    """A register was taken or corrected."""

    register: UUID
    class_id: UUID
    container: UUID
    day: str  # 2027-03-05


@event("registers.absent")
class Absent:
    """A student was marked absent: their guardians may be told."""

    mark: UUID
    student: UUID
    class_id: UUID
    container: UUID
    day: str  # 2027-03-05


EVENTS = [Taken, Absent]
