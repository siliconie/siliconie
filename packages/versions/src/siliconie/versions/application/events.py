"""What versions tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("versions.revision.saved")
class RevisionSaved:
    """``main`` says whether it is on the main branch; ``how`` is how it came about (save, restore, merge or
    copy)."""

    revision: UUID
    repository: UUID
    container: UUID
    kind: str  # of the repository
    branch: UUID
    main: bool
    number: int
    how: str
    person: UUID | None


@event("versions.edition.named")
class EditionNamed:
    edition: UUID
    revision: UUID
    repository: UUID
    container: UUID
    kind: str
    name: str


@event("versions.repository.removed")
class RepositoryRemoved:
    repository: UUID
    container: UUID
    kind: str


EVENTS = [RevisionSaved, EditionNamed, RepositoryRemoved]
