"""What forks tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("forks.fork.made")
class ForkMade:
    repository: UUID  # the copy
    container: UUID
    kind: str
    origin: UUID
    origin_container: UUID
    person: UUID | None


EVENTS = [ForkMade]
