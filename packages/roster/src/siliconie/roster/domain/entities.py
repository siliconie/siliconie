"""What roster keeps. A crew member is a member of a place it gives work to, with a name and phone for the work,
and skills (``driver``, ``motorcycle``, ``captain``...) that say what they can be given. A shift is a time they
work, maybe with an asset (a van, a boat) they use; a cancelled shift stays, marked."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass
class Crew:
    id: UUID
    container_id: UUID
    person: UUID
    name: str
    phone: str = ""
    skills: list[str] = field(default_factory=list)
    active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Shift:
    id: UUID
    container_id: UUID
    crew_id: UUID
    starts_at: datetime
    ends_at: datetime
    asset_id: UUID | None = None
    note: str = ""
    cancelled_at: datetime | None = None
    created_at: datetime | None = None
