"""Quotes. Anyone signed in asks a place for a price (what, how much, by when). The place answers with a quote: priced
lines, a deposit percent, terms, and the last day it can be accepted. A place can also quote someone without being
asked. Accepting bills the deposit now and the rest later through billing; once both are paid the quote is paid."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

OPEN, QUOTED, CLOSED = "open", "quoted", "closed"
DRAFT, SENT, ACCEPTED, DECLINED, EXPIRED, WITHDRAWN, PAID, CANCELLED = (
    "draft", "sent", "accepted", "declined", "expired", "withdrawn", "paid", "cancelled")
SOURCE = "quotes.quote"
MOST_LINES = 100


@dataclass
class Ask:
    id: UUID
    container_id: UUID
    person_id: UUID
    title: str
    details: str = ""
    quantity: str = ""
    unit: str = ""
    needed_by: date | None = None
    contact_name: str = ""
    contact_phone: str = ""
    status: str = OPEN
    closed_reason: str = ""
    created_at: datetime | None = None


@dataclass
class Quote:
    id: UUID
    container_id: UUID
    number: str
    person_id: UUID
    title: str
    request_id: UUID | None = None
    lines: list[dict] = field(default_factory=list)  # [{"description", "quantity", "unit", "unit_price", "total"}]
    currency: str = "TZS"
    total: Decimal = Decimal("0")
    deposit_percent: int = 0
    deposit: Decimal = Decimal("0")
    valid_until: date | None = None
    terms: str = ""
    status: str = DRAFT
    made_by: UUID | None = None
    deposit_invoice: UUID | None = None
    deposit_token: str = ""
    balance_invoice: UUID | None = None
    balance_token: str = ""
    deposit_paid: bool = False
    note: str = ""
    created_at: datetime | None = None
    sent_at: datetime | None = None
    answered_at: datetime | None = None
