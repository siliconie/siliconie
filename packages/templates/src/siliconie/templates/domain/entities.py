"""What a template is: something a place shares so others can make their own from it (a website, a form, a
project), kept as published versions. Making from one leaves a note of what was made."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

DRAFT, PUBLISHED, WITHDRAWN = "draft", "published", "withdrawn"
STATUSES = (DRAFT, PUBLISHED, WITHDRAWN)
PLACE, EVERYONE = "place", "everyone"
VISIBILITIES = (PLACE, EVERYONE)
MOST_TAGS, MOST_BYTES = 10, 500_000


@dataclass
class Template:
    id: UUID
    container_id: UUID  # the place that publishes it
    kind: str
    name: str
    summary: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    visibility: str = PLACE
    status: str = DRAFT
    version: int = 0  # the latest published; 0 never published
    draft: dict[str, Any] = field(default_factory=dict)
    copied_from: UUID | None = None
    uses: int = 0
    hidden_at: datetime | None = None  # the platform's staff took it off offer; the place can't undo that
    hidden_reason: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Version:
    id: UUID
    template_id: UUID
    number: int
    payload: dict[str, Any]
    notes: str = ""
    published_by: UUID | None = None
    published_at: datetime | None = None


@dataclass
class Made:
    """Something a place made from a template."""

    id: UUID
    template_id: UUID
    number: int
    container_id: UUID
    thing_id: str
    label: str = ""
    by: UUID | None = None
    at: datetime | None = None
