"""Billing's records.

An INVOICE belongs to the place that issues it and may say what it bills (``source_type`` and ``source_id``, such
as a booking). Its lines carry a quantity, a unit price and a tax rate; its totals are worked out, never typed. It
is a draft until issued, when it gets its number; then it is issued, partly paid or paid, unless it is voided.

A SCHEDULE splits the total into INSTALMENTS (such as "Deposit 30% now" and "Balance 14 days before"), which
always add up to the total exactly.

A PAYMENT says honestly how sure the place is of it:
    reported    the customer says they paid, such as by bank transfer: not counted
    initiated   an online payment was started: not counted
    received    the place confirms it received the money: counted
    verified    confirmed by the payment provider, or checked a second time: counted
    reconciled  matched against the place's own statement: counted
    failed, cancelled: not counted
Only counted payments lower what is owed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

DRAFT, ISSUED, PARTLY_PAID, PAID, VOID = "draft", "issued", "partially_paid", "paid", "void"
INVOICE_STATUSES = (DRAFT, ISSUED, PARTLY_PAID, PAID, VOID)
OPEN = (ISSUED, PARTLY_PAID)

PENDING, WAIVED = "pending", "waived"
INSTALMENT_STATUSES = (PENDING, PARTLY_PAID, PAID, WAIVED)

REPORTED, INITIATED, RECEIVED, VERIFIED, RECONCILED, FAILED, CANCELLED = (
    "reported", "initiated", "received", "verified", "reconciled", "failed", "cancelled")
PAYMENT_STATUSES = (REPORTED, INITIATED, RECEIVED, VERIFIED, RECONCILED, FAILED, CANCELLED)
COUNTED = (RECEIVED, VERIFIED, RECONCILED)

ONLINE = "online"
PAY_FOR_ME = "pay_for_me"  # others paid it through a Pay For Me request
BY_LINK = (ONLINE, PAY_FOR_ME)  # paid through the invoice's link, never recorded or reported by hand
METHODS = (ONLINE, PAY_FOR_ME, "bank_transfer", "cash", "mobile_money", "cheque", "card_terminal", "other")

ZERO = Decimal("0.00")


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal = ZERO  # percent, such as 18 for 18% VAT
    unit: str = ""


@dataclass
class Invoice:
    id: UUID
    container_id: UUID
    currency: str
    created_by: UUID
    status: str = DRAFT
    number: str = ""  # given when issued: <PREFIX>-<YEAR>-<0001>
    lines: list[dict[str, Any]] = field(default_factory=list)
    subtotal: Decimal = ZERO
    tax_total: Decimal = ZERO
    discount: Decimal = ZERO  # taken off the subtotal and tax, such as a promotion's
    discount_note: str = ""  # what the discount is, such as "Code SAVE10"
    total: Decimal = ZERO
    amount_paid: Decimal = ZERO  # by counted payments
    waived: Decimal = ZERO  # forgiven on waived instalments
    customer_id: UUID | None = None  # a person on the platform, who sees it among their invoices
    customer_place: UUID | None = None  # or a place, whose staff see and pay it among the invoices it was sent
    managed: bool = False  # the package it bills for keeps its payments: none is recorded or undone by hand here
    customer_name: str = ""
    customer_email: str = ""
    customer_phone: str = ""
    issue_date: date | None = None
    due_date: date | None = None
    notes: str = ""
    terms: str = ""
    schedule: list[dict[str, Any]] = field(default_factory=list)  # as asked: label, due_date, amount or percent
    source_type: str = ""
    source_id: str = ""
    token: str = ""  # anyone holding it may see and pay the invoice
    issued_at: datetime | None = None
    paid_at: datetime | None = None
    voided_at: datetime | None = None
    void_reason: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def balance(self) -> Decimal:
        return ZERO if self.status == VOID else max(ZERO, self.total - self.amount_paid - self.waived)

    @property
    def is_open(self) -> bool:
        return self.status in OPEN


@dataclass
class Instalment:
    id: UUID
    invoice_id: UUID
    seq: int
    label: str
    due_date: date
    amount: Decimal
    paid: Decimal = ZERO
    status: str = PENDING
    reminded_at: datetime | None = None
    overdue_at: datetime | None = None

    @property
    def outstanding(self) -> Decimal:
        return ZERO if self.status == WAIVED else max(ZERO, self.amount - self.paid)


@dataclass
class Payment:
    id: UUID
    invoice_id: UUID
    container_id: UUID
    amount: Decimal
    currency: str
    method: str
    status: str
    instalment_id: UUID | None = None
    payment_id: UUID | None = None  # the payments package's payment, for one made online
    reference: str = ""
    note: str = ""
    payer_name: str = ""
    payer_id: UUID | None = None
    recorded_by: UUID | None = None
    received_at: datetime | None = None
    verified_by: UUID | None = None
    verified_at: datetime | None = None
    reconciled_at: datetime | None = None
    failure: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def counted(self) -> bool:
        return self.status in COUNTED
