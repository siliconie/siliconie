"""Ratings."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

LOWEST, HIGHEST = 1, 5
MOST_CRITERIA = 10


@dataclass
class Rating:
    id: UUID
    container_id: UUID
    type: str
    subject_id: str
    person_id: UUID
    score: int
    criteria: dict[str, int] = field(default_factory=dict)
    text: str = ""
    reply: str = ""
    replied_by: UUID | None = None
    replied_at: datetime | None = None
    hidden: bool = False
    hidden_reason: str = ""
    hidden_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
