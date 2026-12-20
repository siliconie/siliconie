"""What merging tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("merging.branch.merged")
class BranchMerged:
    """``partial`` says only some of the source branch's changes were taken."""

    revision: UUID
    repository: UUID
    container: UUID
    kind: str  # of the repository
    source: UUID
    target: UUID
    partial: bool
    person: UUID | None


EVENTS = [BranchMerged]
