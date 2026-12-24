"""What pages tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("pages.published")
class Published:
    site: UUID
    container: UUID
    revision: UUID


EVENTS = [Published]
