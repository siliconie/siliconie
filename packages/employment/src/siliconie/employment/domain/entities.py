"""What employment keeps.

An **employee** is a person's staff record in a place: a staff number, work contacts, private details (birth day,
national id, emergency contact) and whether they are ``active`` or have ``left``. An **employment** is one stint in a
position: its manager, type, arrangement, start and end, and whether it is ``active``, ``suspended`` or ``ended``.
The roles its position grants are given while it is active, and kept here so they can be taken back.

A **contract** is the agreement behind an employment, from a ``draft`` to ``active`` to ``ended`` (or
``cancelled``), and may end on a day. **Events** are its history: hired, moved, suspended and so on, each with what
changed. A **warning** is a disciplinary note the employee can see and acknowledge."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from uuid import UUID

EMPLOYEE = "employee"  # the type other packages name a staff record by
ACTIVE, LEFT = "active", "left"
SUSPENDED, ENDED = "suspended", "ended"
TYPES = ("full_time", "part_time", "contract", "casual", "intern")
ARRANGEMENTS = ("onsite", "remote", "hybrid")
END_REASONS = ("resigned", "dismissed", "redundant", "contract_ended", "retired", "died", "other")

DRAFT, CANCELLED = "draft", "cancelled"
CONTRACT_KINDS = ("permanent", "fixed_term", "probation", "internship", "consultancy")
LEVELS = ("verbal", "written", "final")

HIRED, MOVED, CHANGED, SUSPENDED_EV, REACTIVATED, ENDED_EV = "hired", "moved", "changed", "suspended", "reactivated", \
    "ended"
CONTRACT_EV = "contract"


@dataclass
class Employee:
    id: UUID
    container_id: UUID
    person_id: UUID
    number: str
    work_email: str = ""
    work_phone: str = ""
    birth_day: date | None = None
    national_id: str = ""
    emergency_name: str = ""
    emergency_phone: str = ""
    note: str = ""
    status: str = ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Employment:
    id: UUID
    container_id: UUID
    employee_id: UUID
    position_id: UUID
    manager_id: UUID | None = None
    type: str = "full_time"
    arrangement: str = "onsite"
    start_on: date | None = None
    end_on: date | None = None
    end_reason: str = ""
    status: str = ACTIVE
    granted: list[str] = field(default_factory=list)  # authority assignment ids its position's roles gave
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Contract:
    id: UUID
    container_id: UUID
    employment_id: UUID
    kind: str
    title: str = ""
    terms: str = ""
    start_on: date | None = None
    end_on: date | None = None
    signed_on: date | None = None
    status: str = DRAFT
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Event:
    id: UUID
    employment_id: UUID
    kind: str
    on: date
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)
    note: str = ""
    by: UUID | None = None
    at: datetime | None = None


@dataclass
class Warning:
    id: UUID
    container_id: UUID
    employee_id: UUID
    level: str
    reason: str
    issued_on: date
    expires_on: date | None = None
    by: UUID | None = None
    acknowledged_at: datetime | None = None
    withdrawn: bool = False
    created_at: datetime | None = None
