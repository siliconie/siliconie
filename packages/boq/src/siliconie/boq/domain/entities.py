"""What boq keeps.

A **bill** is a list of **lines**: sections, and items with a unit, a quantity and a rate. A **version** is the bill
frozen at one moment; offers and measurements stand on a version. An **offer** is someone's rates against it. A
**measurement** says how much of each line is done to date."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0")

# Lines
SECTION, ITEM = "section", "item"
MAX_LINES, MAX_DEPTH, MAX_SPECS = 2000, 4, 30
MAX_WORKINGS, MAX_VALUES = 200, 12  # rows of workings on an item, and values in a row

# Bills
ACTIVE, ARCHIVED = "active", "archived"

# Offers and measurements
DRAFT, SUBMITTED, FINAL = "draft", "submitted", "final"

# How a spec is checked against what is offered: equal, at least, at most, between (value to max), or only read
EQ, GTE, LTE, BETWEEN, TEXT = "eq", "gte", "lte", "between", "text"
SPEC_OPS = (EQ, GTE, LTE, BETWEEN, TEXT)


@dataclass
class Bill:
    id: UUID
    container_id: UUID
    title: str
    reference: str = ""
    currency: str = "TZS"
    notes: str = ""
    subject_type: str = ""  # what it is about, such as a tender; another package's type and id
    subject_id: str = ""
    status: str = ACTIVE
    versions: int = 0
    show_workings: bool = False  # let people who price it see how the quantities were worked out
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Line:
    id: UUID
    bill_id: UUID
    kind: str
    title: str
    parent_id: UUID | None = None  # the section it is in
    position: int = 0  # among the lines of the same section
    description: str = ""
    unit: str = ""
    quantity: Decimal | None = None  # 0: "rate only", priced for work that may come
    rate: Decimal | None = None  # the owner's own estimate; on a provisional item, what every offer carries
    provisional: bool = False
    specs: list[dict[str, Any]] = field(default_factory=list)
    code: str = ""  # its own reference on the bill, such as "A" or "61.02"
    origin: str = ""  # what it is called where it came from, such as an estimate; only for the owner
    workings: list[dict[str, Any]] = field(default_factory=list)  # how the quantity came about: see rules.workings
    number: str = ""  # 1.2.3, from the order; worked out, never kept


@dataclass
class Version:
    id: UUID
    bill_id: UUID
    container_id: UUID
    number: int
    currency: str
    total: Decimal | None  # None while an item has no rate
    lines: list[Line] = field(default_factory=list)
    note: str = ""
    show_workings: bool = False
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class OfferLine:
    line: UUID
    quantity: Decimal
    rate: Decimal
    specs: dict[str, Any] = field(default_factory=dict)  # spec key -> what is offered
    note: str = ""
    lead_days: int | None = None


@dataclass
class Offer:
    id: UUID
    version_id: UUID
    container_id: UUID  # the place whose bill it answers
    subject_type: str
    subject_id: str
    lines: list[OfferLine] = field(default_factory=list)
    status: str = DRAFT
    total: Decimal = ZERO
    complete: bool = False  # every item at its full quantity
    revision: int = 1
    revises: UUID | None = None
    note: str = ""
    created_at: datetime | None = None
    submitted_at: datetime | None = None


@dataclass
class Measurement:
    id: UUID
    bill_id: UUID
    container_id: UUID
    version_id: UUID
    number: int
    offer_id: UUID | None = None  # whose rates value it; the version's own without one
    quantities: dict[UUID, Decimal] = field(default_factory=dict)  # done to date, by line
    status: str = DRAFT
    value: Decimal = ZERO  # to date
    previous: Decimal = ZERO  # the last finished measurement's value
    measured_on: date | None = None
    note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    finished_at: datetime | None = None
