"""What affiliates keeps.

A **program** is a place's offer: a share of what referred buyers pay, how long a code counts after a buyer used
it, and how long a commission waits before it can be paid (so returns come first). An **affiliate** is a person in
a program, with a code they share. A **referral** says a buyer came through an affiliate's code, until it expires;
the latest code wins. A **commission** is earned when a referred buyer pays an order; it waits (pending), then may
be paid (approved), follows refunds and cancellations, and is taken by a **payout** the place records. Once paid, a
later refund adds a negative adjustment that the next payout nets off.

The platform's root may run a program on its **fees**: a person who used a code and then makes a place directly under
the platform refers that place (a business), and the platform's fees on the place's payments earn the affiliate
their share for ``earn_days``. A program may pay commissions straight into affiliates' **wallets** once they may be
paid, where a package that keeps wallets is installed."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0")

# Affiliates
PENDING, APPROVED, SUSPENDED, LEFT = "pending", "approved", "suspended", "left"
AFFILIATE_STATES = (PENDING, APPROVED, SUSPENDED, LEFT)

# Commissions (pending and approved as above)
REJECTED, REVERSED, PAID = "rejected", "reversed", "paid"
COMMISSION_STATES = (PENDING, APPROVED, REJECTED, REVERSED, PAID)
OPEN = (PENDING, APPROVED)  # still counting towards what is owed

CASH, BANK, MOBILE_MONEY, WALLET, OTHER = "cash", "bank", "mobile_money", "wallet", "other"
METHODS = (CASH, BANK, MOBILE_MONEY, WALLET, OTHER)

PERSON, PLACE = "person", "place"  # who a referral is for: a buyer, or a place (a business) on fee programs
ORDER, FEE = "order", "fee"  # what earned a commission: an order paid, or a platform fee on a referred place's payment


@dataclass
class Program:
    id: UUID
    container_id: UUID
    percent: Decimal = Decimal("5")
    window_days: int = 30  # a code counts this long after the buyer used it
    hold_days: int = 14  # a commission waits this long before it may be paid
    open: bool = True  # joining needs no approval
    terms: str = ""
    active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None
    on_fees: bool = False  # the platform's root only: earns a share of its fees on referred places' payments
    earn_days: int = 365  # on fee programs: how long a referred place's fees earn after it was referred
    to_wallet: bool = False  # commissions go into the affiliate's wallet once they may be paid


@dataclass
class Affiliate:
    id: UUID
    container_id: UUID
    person: UUID | None
    code: str
    status: str = PENDING
    percent: Decimal | None = None  # the place may give one affiliate its own rate
    payout_note: str = ""  # how they like to be paid, such as a mobile money number
    clicks: int = 0
    joined_at: datetime | None = None
    decided_at: datetime | None = None


@dataclass
class Referral:
    id: UUID
    container_id: UUID
    buyer: UUID
    affiliate_id: UUID
    at: datetime
    expires_at: datetime
    subject: str = PERSON  # PLACE: ``buyer`` is a place the affiliate referred to a fee program


@dataclass
class Commission:
    id: UUID
    container_id: UUID
    affiliate_id: UUID
    order_id: UUID
    order_number: str
    currency: str
    base: Decimal  # what the buyer paid for the goods, after discounts, before delivery
    percent: Decimal
    amount: Decimal  # what the affiliate earns; negative for an adjustment after payout
    buyer: UUID | None = None
    status: str = PENDING
    adjustment: bool = False
    note: str = ""
    matures_at: datetime | None = None
    payout_id: UUID | None = None
    created_at: datetime | None = None
    decided_at: datetime | None = None
    source: str = ORDER  # FEE: ``order_id`` is the payment, ``base`` the platform's fee on it
    business: UUID | None = None  # on a fee: the referred place that paid it


@dataclass
class Payout:
    id: UUID
    container_id: UUID
    affiliate_id: UUID
    currency: str
    amount: Decimal
    method: str
    reference: str = ""
    note: str = ""
    commissions: list[UUID] = field(default_factory=list)
    created_by: UUID | None = None
    created_at: datetime | None = None
