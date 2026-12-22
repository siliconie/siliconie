"""What positions keeps.

A **job** is the work, apart from anyone doing it: "Accountant", with what it involves, what it needs, its family
and level, and a pay range. A **position** is a seat in the organisation for that job: in a unit (the place, or a
department or branch inside it), reporting to another position, with how many people may hold it (its
**headcount**) and the **roles** its holders are given in the place. It is ``open``, ``frozen`` (kept, not to be
filled) or ``closed``. Who holds it comes from another package, such as employment, that plugs in
``positions.holders``.

A **career path** says one position commonly leads to another. A **successor** is a person who could take a
position on, and how ready they are."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

POSITION = "position"  # the type other packages name a position by
OPEN, FROZEN, CLOSED = "open", "frozen", "closed"
STATUSES = (OPEN, FROZEN, CLOSED)
READY_NOW, READY_SOON, READY_LATER = "now", "1_2_years", "3_years"
READINESS = (READY_NOW, READY_SOON, READY_LATER)


@dataclass
class Job:
    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    responsibilities: str = ""
    requirements: str = ""
    family: str = ""  # such as finance or engineering
    level: str = ""  # such as junior, senior or L3
    pay_min: Decimal | None = None
    pay_max: Decimal | None = None
    currency: str = ""
    archived: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Position:
    id: UUID
    container_id: UUID
    job_id: UUID
    title: str = ""  # its own; the job's unless said
    unit_id: UUID | None = None  # the department or branch it is in; the place itself unless said
    reports_to_id: UUID | None = None
    headcount: int = 1
    roles: list[str] = field(default_factory=list)  # role codes its holders are given in the place
    cost_centre: str = ""
    status: str = OPEN
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Path:
    id: UUID
    container_id: UUID
    from_id: UUID
    to_id: UUID
    note: str = ""


@dataclass
class Successor:
    id: UUID
    position_id: UUID
    person_id: UUID
    readiness: str = READY_SOON
    note: str = ""
    created_at: datetime | None = None
