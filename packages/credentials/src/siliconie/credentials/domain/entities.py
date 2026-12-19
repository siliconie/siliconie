"""What credentials keeps: kinds, records, shares and checks."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

PLACE, PERSON, ANY = "place", "person", "any"
ABOUT = (PLACE, PERSON, ANY)

ACTIVE, WITHDRAWN = "active", "withdrawn"

# How a record, or a needed kind, stands on a day.
VALID, NOT_STARTED, EXPIRED, MISSING = "valid", "not_started", "expired", "missing"

REMIND_DAYS = [60, 30, 7]
MAX_REMINDERS = 6


@dataclass
class Kind:
    id: UUID
    container_id: UUID
    title: str
    about: str = ANY
    guide: str = ""  # who issues it, what it should show
    needs_expiry: bool = True
    needs_number: bool = False
    needs_file: bool = False
    remind_days: list[int] = field(default_factory=lambda: list(REMIND_DAYS))  # days before it expires
    retired: bool = False


@dataclass
class Record:
    id: UUID
    container_id: UUID  # the place that keeps it; the platform's root for a person's own
    title: str
    kind_id: UUID | None = None  # None: something without a kind, known by its title
    person_id: UUID | None = None  # who it is about; None: the place itself
    own: bool = False  # kept by that person, not by the place
    issuer: str = ""
    number: str = ""
    starts_on: date | None = None
    expires_on: date | None = None  # the last day it holds
    file_id: UUID | None = None
    note: str = ""  # for those who keep it; never shown to others
    keeper_id: UUID | None = None  # who looks after it and is reminded
    replaces_id: UUID | None = None
    status: str = ACTIVE
    reason: str = ""  # why it was withdrawn
    created_by: UUID | None = None
    created_at: datetime | None = None

    def state(self, on: date) -> str:
        if self.status == WITHDRAWN:
            return WITHDRAWN
        if self.expires_on is not None and self.expires_on < on:
            return EXPIRED
        return NOT_STARTED if self.starts_on is not None and self.starts_on > on else VALID


@dataclass
class Share:
    id: UUID
    record_id: UUID
    container_id: UUID  # the place that may see it
    owner: str = ""  # the type of the thing it was given for; empty when the holder shared it directly
    subject_id: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    ended_at: datetime | None = None


@dataclass
class Check:
    id: UUID
    record_id: UUID
    container_id: UUID  # the place that checked
    person_id: UUID
    passed: bool
    note: str = ""
    at: datetime | None = None
