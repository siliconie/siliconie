"""What positions tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("positions.position.created")
class PositionCreated:
    position: UUID
    container: UUID
    job: UUID


@event("positions.position.changed")
class PositionChanged:
    """Its roles, reporting line, headcount or status changed. ``roles`` are its roles now: holders follow them."""

    position: UUID
    container: UUID
    status: str
    roles: list[str]
    reports_to: UUID | None


EVENTS = [PositionCreated, PositionChanged]
