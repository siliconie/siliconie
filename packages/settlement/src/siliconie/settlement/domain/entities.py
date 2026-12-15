"""What settlement keeps. An entry says one place owes another an amount, for something (``source_type`` and
``source_id``, such as a shipment) and why (``kind``: cash collected for it, a fee, a claim). Entries between two
places in one currency net off. A payout pays the net from the place that owes to the other, taking every open
entry between them with it: recorded by hand (cash, bank), or sent through payments (mobile money), when it
counts once payments says it succeeded and gives its entries back if it failed."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0")
CASH, BANK, MOBILE_MONEY, OTHER = "cash", "bank", "mobile_money", "other"
METHODS = (CASH, BANK, MOBILE_MONEY, OTHER)
PENDING, PAID, FAILED = "pending", "paid", "failed"


@dataclass
class Entry:
    id: UUID
    payer: UUID  # the place that owes
    payee: UUID  # the place owed
    currency: str
    amount: Decimal
    kind: str
    source_type: str = ""
    source_id: str = ""
    memo: str = ""
    payout_id: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Payout:
    id: UUID
    payer: UUID
    payee: UUID
    currency: str
    amount: Decimal
    method: str
    status: str = PENDING
    reference: str = ""
    note: str = ""
    payment_id: UUID | None = None
    entries: list[UUID] = field(default_factory=list)
    created_by: UUID | None = None
    created_at: datetime | None = None
    paid_at: datetime | None = None
