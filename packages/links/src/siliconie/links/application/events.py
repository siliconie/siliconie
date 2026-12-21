"""What links tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("links.link.made")
class LinkMade:
    link: UUID
    container: UUID
    kind: str
    from_type: str
    from_id: str
    to_type: str
    to_id: str
    status: str  # confirmed, or suggested when it waits for a decision
    by: UUID | None


@event("links.link.decided")
class LinkDecided:
    link: UUID
    container: UUID
    kind: str
    status: str  # confirmed or rejected
    suggested_by: UUID | None
    by: UUID | None


@event("links.link.removed")
class LinkRemoved:
    link: UUID
    container: UUID
    kind: str
    by: UUID | None


EVENTS = [LinkMade, LinkDecided, LinkRemoved]
