"""Deduction rules, pay runs and payslips."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

PERCENT, FIXED, BANDS = "percent", "fixed", "bands"
DEDUCTION_KINDS = (PERCENT, FIXED, BANDS)
GROSS, TAXABLE = "gross", "taxable"
BASES = (GROSS, TAXABLE)
DRAFT, APPROVED, PAID, CANCELLED = "draft", "approved", "paid", "cancelled"
RUN_STATUSES = (DRAFT, APPROVED, PAID, CANCELLED)
EARNING, DEDUCTION, EMPLOYER = "earning", "deduction", "employer"
CENT = Decimal("0.01")
MOST_DAYS = 31
SENT, PAID_OUT, FAILED, BY_HAND = "sent", "paid", "failed", "by_hand"  # a payslip's payout, through payments
MOBILE_MONEY, BANK = "mobile_money", "bank"
PAY_TO_METHODS = (MOBILE_MONEY, BANK)


@dataclass
class Deduction:
    """A rule a place applies to every payslip."""

    id: UUID
    container_id: UUID
    name: str
    kind: str  # percent of the basis, a fixed amount, or progressive bands
    basis: str = GROSS  # gross pay, or taxable pay (gross less what comes off before tax)
    rate: Decimal | None = None  # percent, for percent
    amount: Decimal | None = None  # for fixed
    bands: list[dict[str, Any]] = field(default_factory=list)  # [{"over": "270000", "rate": "8"}, ...] ascending
    before_tax: bool = False  # comes off before taxable pay is worked out (like the employee's NSSF)
    employer: bool = False  # paid by the employer on top, not taken from pay (like SDL)
    active: bool = True
    position: int = 0  # the order it is shown and worked out in
    created_at: datetime | None = None


@dataclass
class Run:
    id: UUID
    container_id: UUID
    start_on: date
    end_on: date
    pay_on: date
    currency: str
    status: str = DRAFT
    people: list[UUID] = field(default_factory=list)  # chosen people; empty: all the place's staff
    gross: Decimal = Decimal("0.00")
    deductions: Decimal = Decimal("0.00")
    employer: Decimal = Decimal("0.00")
    net: Decimal = Decimal("0.00")
    prepared_by: UUID | None = None
    prepared_at: datetime | None = None
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    paid_at: datetime | None = None
    paid_on: date | None = None
    reference: str = ""
    note: str = ""
    created_at: datetime | None = None


@dataclass
class Payslip:
    id: UUID
    run_id: UUID
    container_id: UUID
    person_id: UUID
    currency: str
    lines: list[dict[str, Any]] = field(default_factory=list)  # [{"type": "earning", "name": "Base pay", "amount"}]
    gross: Decimal = Decimal("0.00")
    taxable: Decimal = Decimal("0.00")
    deductions: Decimal = Decimal("0.00")
    employer: Decimal = Decimal("0.00")
    net: Decimal = Decimal("0.00")
    left_out: list[str] = field(default_factory=list)  # what could not be counted, such as pay in another currency
    payout: str = ""  # how the net pay went out: sent, paid, failed or by_hand; empty: not yet
    payment_id: UUID | None = None
    payout_reference: str = ""


@dataclass
class PayTo:
    """Where a person's pay goes at a place: a mobile money number or a bank account."""

    id: UUID
    container_id: UUID
    person_id: UUID
    method: str = MOBILE_MONEY
    account: str = ""
    network: str = ""  # such as vodacom or airtel, or the bank's name
    name: str = ""  # the name on the account
    updated_by: UUID | None = None
    updated_at: datetime | None = None
