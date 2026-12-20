"""What merging keeps: only the merges that took some of a branch's changes. Versions records the whole ones."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass
class Picked:
    """Some of the changes behind ``source_id`` were taken into ``revision_id``. The next merge between the two
    counts these items as settled, and still finds the rest."""

    id: UUID
    repository_id: UUID
    revision_id: UUID
    source_id: UUID
    items: list[UUID] = field(default_factory=list)
    created_at: datetime | None = None
