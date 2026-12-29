"""What templates tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("templates.published")
class Published:
    template: UUID
    container: UUID
    number: int


@event("templates.made")
class Made:
    template: UUID
    container: UUID  # where the thing was made
    thing: str
    kind: str


@event("templates.hidden")
class Hidden:
    template: UUID
    container: UUID


EVENTS = [Published, Made, Hidden]
