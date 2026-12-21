"""What credit keeps.

A **customer** of a place may buy now and pay later, up to a **limit**. What they owe is their **balance**; below zero,
the place owes them. The balance changes only by **movements**: a charge, a payment, an adjustment, a refund of a
payment, or the undoing of one of these. A movement is never changed, and each stands beside an entry in the place's
books. Balances are in the currency of those books.

A **repayment** is money asked for through payments. It becomes a movement once payments confirms it, never before."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0.00")

CHARGE, PAYMENT, ADJUSTMENT, REFUND, UNDO = "charge", "payment", "adjustment", "refund", "undo"
KINDS = (CHARGE, PAYMENT, ADJUSTMENT, REFUND, UNDO)

CASH, MOBILE_MONEY, BANK = "cash", "mobile_money", "bank"  # how money recorded by hand came in
METHODS = (CASH, MOBILE_MONEY, BANK)

WAITING, PAID, FAILED = "waiting", "paid", "failed"

FINE, NEAR, FULL = 0, 1, 2  # how much of a limit is used
NEAR_PERCENT = 90
MOST = Decimal("9999999999999.99")


@dataclass
class Customer:
    id: UUID
    container_id: UUID
    name: str
    phone: str = ""
    email: str = ""
    notes: str = ""  # for staff; the customer never sees it
    person_id: UUID | None = None  # the person on the platform, who then sees what they owe
    limit: Decimal = field(default_factory=lambda: ZERO)  # 0: no credit
    balance: Decimal = field(default_factory=lambda: ZERO)
    frozen: bool = False  # no new credit for now
    closed: bool = False  # not a customer any more; owes nothing
    owing_since: datetime | None = None  # when the oldest part of what they owe was charged
    charged_at: datetime | None = None
    paid_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def available(self) -> Decimal:
        """How much more they may take on credit."""
        return ZERO if self.frozen or self.closed else max(ZERO, self.limit - self.balance)


@dataclass
class Movement:
    id: UUID
    container_id: UUID
    customer_id: UUID
    kind: str
    delta: Decimal  # above zero: they owe more
    balance: Decimal  # after it
    note: str = ""  # the customer sees it
    method: str = ""  # how a payment came in
    source: str = ""  # the package whose sale it is for, and its own id for that sale
    reference: str = ""
    against: UUID | None = None  # the account in the books on the other side
    entry_id: UUID | None = None  # its entry there; finance books payments made online by itself
    payment_id: UUID | None = None  # the payment or refund in payments
    undoes: UUID | None = None
    undone_by: UUID | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Repayment:
    id: UUID
    container_id: UUID
    customer_id: UUID
    amount: Decimal
    currency: str
    status: str = WAITING
    payment_id: UUID | None = None
    failure: str = ""
    asked_by: UUID | None = None  # the customer, or who asked them at the place
    created_at: datetime | None = None
    updated_at: datetime | None = None
