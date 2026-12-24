"""What gradebook tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("gradebook.published")
class Published:
    """An assessment's marks are out: students and guardians may see them."""

    assessment: UUID
    class_id: UUID
    container: UUID


EVENTS = [Published]
