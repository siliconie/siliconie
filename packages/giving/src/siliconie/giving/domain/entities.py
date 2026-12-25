"""Giving: a place (a church, a mosque, a charity, an alumni body) keeps funds people give to: tithes, offerings, a
building fund, welfare. A gift is recorded by staff (cash, a bank transfer, a cheque) or given online through
payments, and gets a receipt number. A gift is never changed: a wrong one is voided, with who did it and why, and
entered again; its receipt number is never used twice. People pledge to give an amount to a fund over time, and
the pledge's progress is what they gave towards it. Once a year a person gets a giving statement, which keeps what
it said when it was issued."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

CATEGORIES = ("tithe", "offering", "thanksgiving", "first_fruits", "building", "missions", "welfare", "special",
              "other")
METHODS = ("cash", "mobile_money", "bank_transfer", "cheque", "card", "other")
ONLINE = "online"
ACTIVE, ARCHIVED = "active", "archived"
PENDING, RECORDED, VOIDED, FAILED = "pending", "recorded", "voided", "failed"
FREQUENCIES = ("one_time", "weekly", "monthly", "quarterly", "yearly")
FULFILLED, CANCELLED = "fulfilled", "cancelled"
ISSUED = "issued"
RECEIPT, STATEMENT = "receipt", "statement"


@dataclass
class Fund:
    id: UUID
    container_id: UUID
    name: str
    code: str = ""
    category: str = "offering"
    description: str = ""
    online: bool = True  # people may give to it online
    on_statements: bool = True
    sort_order: int = 0
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Gift:
    id: UUID
    container_id: UUID
    fund_id: UUID
    amount: Decimal
    currency: str
    given_on: date
    method: str
    person_id: UUID | None = None  # the giver, when known and they have an account
    donor_name: str = ""
    anonymous: bool = False  # kept from everyone but the treasury
    pledge_id: UUID | None = None
    reference: str = ""
    note: str = ""
    status: str = RECORDED
    receipt_number: str = ""
    payment_id: UUID | None = None
    sheet_id: UUID | None = None  # the cash count sheet it was posted from
    recorded_by: UUID | None = None
    recorded_at: datetime | None = None
    voided_by: UUID | None = None
    voided_at: datetime | None = None
    void_reason: str = ""
    created_at: datetime | None = None


@dataclass
class Pledge:
    id: UUID
    container_id: UUID
    person_id: UUID
    fund_id: UUID
    total: Decimal
    currency: str
    starts_on: date
    frequency: str = "one_time"
    instalment: Decimal = Decimal("0")
    ends_on: date | None = None
    status: str = ACTIVE
    note: str = ""
    fulfilled_on: date | None = None
    cancel_reason: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Statement:
    id: UUID
    container_id: UUID
    person_id: UUID
    number: str
    year: int
    currency: str
    total: Decimal
    lines: list[dict[str, Any]] = field(default_factory=list)  # [{"fund", "name", "amount", "gifts"}]
    status: str = ISSUED
    issued_by: UUID | None = None
    issued_at: datetime | None = None
    void_reason: str = ""
