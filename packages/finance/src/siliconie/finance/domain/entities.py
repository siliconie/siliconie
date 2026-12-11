"""A place's books, kept by double entry.

Every place has one book, in one currency, and a chart of accounts: assets, liabilities, equity, income and
expenses. Each journal entry moves amounts between accounts in lines; its debits always equal its credits. An
entry is never changed: a mistake is undone by a reversing entry. Money that moves through payments is booked by
itself when the payment succeeds; a *request* remembers which account money asked for through finance belongs to.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

ASSET, LIABILITY, EQUITY, INCOME, EXPENSE = "asset", "liability", "equity", "income", "expense"
TYPES = (ASSET, LIABILITY, EQUITY, INCOME, EXPENSE)
DEBIT_NORMAL = (ASSET, EXPENSE)  # their balance grows with debits; the others' with credits

# The accounts every book starts with. ``role`` lets finance find them whatever they are renamed to.
CASH, MOBILE_MONEY, BANK, RECEIVABLES = "cash", "mobile_money", "bank", "receivables"
PAYABLES, OWNERS = "payables", "equity"
SALES, REFUNDS, OTHER_INCOME = "sales", "refunds", "other_income"
EXPENSES, PAYOUTS = "expenses", "payouts"
CHART = (
    ("1000", "Cash", ASSET, CASH),
    ("1100", "Mobile money", ASSET, MOBILE_MONEY),
    ("1200", "Bank", ASSET, BANK),
    ("1300", "Money owed to us", ASSET, RECEIVABLES),
    ("2000", "Money we owe", LIABILITY, PAYABLES),
    ("3000", "Owner's equity", EQUITY, OWNERS),
    ("4000", "Sales", INCOME, SALES),
    ("4100", "Refunds given", INCOME, REFUNDS),
    ("4900", "Other income", INCOME, OTHER_INCOME),
    ("5000", "General expenses", EXPENSE, EXPENSES),
    ("5100", "Payments sent", EXPENSE, PAYOUTS),
)

MANUAL, PAYMENTS = "manual", "payments"  # where an entry came from

COLLECT, PAY_OUT, REFUND = "collect", "pay_out", "refund"
WAITING, BOOKED, FAILED = "waiting", "booked", "failed"


@dataclass
class Book:
    container_id: UUID
    currency: str
    next_number: int = 1
    created_at: datetime | None = None


@dataclass
class Account:
    id: UUID
    container_id: UUID
    code: str
    name: str
    type: str
    role: str = ""
    active: bool = True
    description: str = ""
    created_at: datetime | None = None

    @property
    def debit_normal(self) -> bool:
        return self.type in DEBIT_NORMAL


@dataclass
class Line:
    account_id: UUID
    debit: Decimal = field(default_factory=lambda: Decimal("0"))
    credit: Decimal = field(default_factory=lambda: Decimal("0"))
    memo: str = ""
    id: int | None = None


@dataclass
class Entry:
    id: UUID
    container_id: UUID
    number: int
    date: date
    memo: str
    lines: list[Line]
    source: str = MANUAL
    source_ref: str = ""  # for a payment's entry, the payment's id
    reverses: UUID | None = None
    reversed_by: UUID | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None

    @property
    def total(self) -> Decimal:
        return sum((line.debit for line in self.lines), Decimal("0"))


@dataclass
class Request:
    """Money asked for, sent or given back through payments, and the account it is booked against."""

    id: UUID
    container_id: UUID
    kind: str
    account_id: UUID  # the account on the other side of the money: income, an expense, refunds given
    payment_id: UUID | None = None
    memo: str = ""
    status: str = WAITING
    entry_id: UUID | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
