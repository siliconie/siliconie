"""Defects and liability periods. A defect is something wrong that someone must put right: a cracked tile, a
leaking tap, a door that sticks. It is raised against what it is about (a site, a unit, a handover), given to
someone to fix by a day, fixed with a note and photos, then checked and closed by someone other than whoever
fixed it, or reopened. Whoever it was given to can dispute it. A liability period says how long after handover
defects are still the builder's to fix."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

PRIORITIES = ("low", "medium", "high", "urgent")
OPEN, FIXED, CLOSED, WITHDRAWN = "open", "fixed", "closed", "withdrawn"


@dataclass
class Defect:
    id: UUID
    container_id: UUID
    number: str
    title: str
    location: str = ""
    about: dict = field(default_factory=dict)  # {"kind", "id"}
    trade: str = ""  # plumbing, electrical, finishes...
    priority: str = "medium"
    description: str = ""
    photos: list = field(default_factory=list)
    raised_by: UUID | None = None
    raised_at: datetime | None = None
    assignee_id: UUID | None = None
    due_on: date | None = None
    status: str = OPEN
    in_liability: bool | None = None  # raised within the liability period of what it is about, if there is one
    disputed: str = ""  # why the assignee says it isn't theirs, while it is open
    fixed_by: UUID | None = None
    fixed_at: datetime | None = None
    fix_note: str = ""
    fix_photos: list = field(default_factory=list)
    closed_by: UUID | None = None
    closed_at: datetime | None = None
    history: list = field(default_factory=list)  # [{"at", "by", "what", "note"}]


@dataclass
class Period:
    id: UUID
    container_id: UUID
    about: dict  # {"kind", "id"}
    name: str
    handed_over_on: date
    months: int
    ends_on: date
    notes: str = ""
