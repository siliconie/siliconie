"""Compensation: what each person is paid here, as lines (base pay, allowances, one-off bonuses) changed through
proposals someone else approves; and benefit plans people are enrolled in."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

BASE, ALLOWANCE, BONUS = "base", "allowance", "bonus"
LINE_KINDS = (BASE, ALLOWANCE, BONUS)
FREQUENCIES = ("hourly", "daily", "weekly", "fortnightly", "monthly", "yearly", "once")
PER_MONTH = {"hourly": Decimal(173), "daily": Decimal(22), "weekly": Decimal(52) / 12,
             "fortnightly": Decimal(26) / 12, "monthly": Decimal(1), "yearly": Decimal(1) / 12}
REASONS = ("hire", "raise", "promotion", "adjustment", "correction", "bonus", "allowance", "end")

PROPOSED, APPLIED, DECLINED, CANCELLED = "proposed", "applied", "declined", "cancelled"
CHANGE_STATUSES = (PROPOSED, APPLIED, DECLINED, CANCELLED)

BENEFIT_TYPES = ("health", "pension", "life", "dental", "transport", "education", "meals", "other")
ACTIVE, ENDED, RETIRED = "active", "ended", "retired"


@dataclass
class Line:
    """One thing someone is paid: base pay (one at a time), an allowance, or a bonus paid once."""

    id: UUID
    container_id: UUID
    person_id: UUID
    kind: str
    name: str
    amount: Decimal
    currency: str
    frequency: str
    start_on: date
    end_on: date | None = None
    change_id: UUID | None = None


@dataclass
class Change:
    """A proposed change to someone's pay: a new line, or the end of one. Applied once someone else approves it."""

    id: UUID
    container_id: UUID
    person_id: UUID
    kind: str
    reason: str
    note: str = ""
    name: str = ""
    amount: Decimal | None = None
    currency: str = ""
    frequency: str = "monthly"
    start_on: date | None = None
    end_on: date | None = None
    ends_line_id: UUID | None = None  # the line it ends, for an end
    status: str = PROPOSED
    proposed_by: UUID | None = None
    decided_by: UUID | None = None
    decision_note: str = ""
    created_at: datetime | None = None
    decided_at: datetime | None = None
    outside_range: bool = False  # base pay outside the person's job's pay range when proposed


@dataclass
class Plan:
    id: UUID
    container_id: UUID
    name: str
    type: str
    description: str = ""
    provider: str = ""
    cost: Decimal | None = None  # a month, for one person
    currency: str = ""
    employer_share: Decimal | None = None  # percent of the cost the place pays
    dependants: int = 0  # how many dependants a person may add
    self_enrol: bool = False  # members may join it themselves
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Benefit:
    id: UUID
    container_id: UUID
    plan_id: UUID
    person_id: UUID
    start_on: date
    end_on: date | None = None
    status: str = ACTIVE
    dependants: list[dict[str, Any]] = field(default_factory=list)  # [{"name", "relation"}]
    created_at: datetime | None = None
