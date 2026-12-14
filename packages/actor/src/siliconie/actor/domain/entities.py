"""Actor's records, as plain data.

Every actor has one base record, whatever its kind. A kind that needs data of its own keeps it in its own record,
whose id is the base record's id (an organisation's is below). Ids never change, so whatever points at an actor
keeps pointing at it when its kind's details move between packages."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

ACTIVE, LOCKED, CLOSED, ARCHIVED = "active", "locked", "closed", "archived"
STATUSES = (ACTIVE, LOCKED, CLOSED, ARCHIVED)


@dataclass
class Actor:
    """What every kind of actor has: its kind (a concrete type below ``actor``), how it is shown, and whether it
    is active. ``avatar_file_id`` is a file a storage package keeps; actor never resolves it."""

    id: UUID
    kind: str
    created_at: datetime
    display_name: str = ""
    avatar_file_id: UUID | None = None
    status: str = ACTIVE

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


@dataclass
class Organisation:
    """An organisation's own part: what it stands for, such as a container acting as itself. It never signs in;
    people act for it. At most one organisation stands for each ``(represents_kind, represents)``."""

    id: UUID
    represents_kind: str = ""
    represents: str = ""
