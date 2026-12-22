"""What leave keeps.

A **kind** of leave is in a place's list: annual, sick, maternity, study. It says how many days a year each person
gets, whether it is paid, how many unused days carry into the next year, how much notice it needs, and whether a
balance may go below zero. A person's **balance** of a kind in a year is their allowance, what came over from last
year and any adjustment; what they took and what waits are worked out from their requests.

A **request** asks for days off, from a day to a day, perhaps starting or ending at midday. It counts working days,
leaving out the place's **holidays**. It waits, then is approved or rejected, or the person cancels it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

REQUEST = "leave.request"  # the type approvals knows a request by
PENDING, APPROVED, REJECTED, CANCELLED = "pending", "approved", "rejected", "cancelled"
STATUSES = (PENDING, APPROVED, REJECTED, CANCELLED)
HOLDING = (PENDING, APPROVED)  # what counts against a balance
BY_MANAGER, BY_STAFF, BY_FLOW = "manager", "staff", "approvals"


@dataclass
class Kind:
    id: UUID
    container_id: UUID
    name: str
    paid: bool = True
    days_a_year: Decimal = Decimal("0")
    carry_most: Decimal = Decimal("0")
    notice_days: int = 0
    may_go_below: bool = False
    half_days: bool = True
    archived: bool = False


@dataclass
class Balance:
    id: UUID
    container_id: UUID
    person_id: UUID
    kind_id: UUID
    year: int
    allowance: Decimal
    carried: Decimal = Decimal("0")
    adjustment: Decimal = Decimal("0")
    note: str = ""


@dataclass
class Holiday:
    id: UUID
    container_id: UUID
    day: date
    name: str


@dataclass
class Request:
    id: UUID
    container_id: UUID
    person_id: UUID
    kind_id: UUID
    start_on: date
    end_on: date
    days: Decimal
    start_half: bool = False  # starts at midday
    end_half: bool = False  # ends at midday
    reason: str = ""
    status: str = PENDING
    approver_id: UUID | None = None  # the manager who decides, when one does
    via: str = BY_MANAGER
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    decision_note: str = ""
    created_at: datetime | None = None
