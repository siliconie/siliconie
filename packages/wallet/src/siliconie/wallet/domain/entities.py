"""What wallet keeps.

A **wallet** is money one person keeps on the platform, in one currency. The money itself is in payments' ledger, in
an escrow of its own named ``wallet:<id>``, held by the platform's root place; that ledger is the truth, and its check
covers every wallet. Wallet keeps the **movements** a person reads in their statement, the **top-ups** they asked
for by mobile money, and the **withdrawals** they sent back to a phone. Money sent from one person to another moves
between their two escrows, and is a movement in each wallet."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0.00")
MOST = Decimal("9999999999999.99")

ACTIVE, FROZEN = "active", "frozen"

TOP_UP, PAYMENT, REFUND = "top_up", "payment", "refund"  # what moved a wallet's money
SENT, RECEIVED = "sent", "received"  # money sent to another person, or from one
WITHDRAWAL, RETURNED = "withdrawal", "returned"  # money sent to a phone, or back from a withdrawal that failed
EARNED = "earned"  # money a place or the platform paid in, such as an affiliate's commission

WAITING, DONE, FAILED, KEPT = "waiting", "done", "failed", "kept"  # a top-up; kept: paid, but not in the wallet


def escrow(wallet_id: UUID) -> str:
    """The escrow in payments' ledger that holds a wallet's money."""
    return f"wallet:{wallet_id}"


@dataclass
class Wallet:
    id: UUID
    person_id: UUID
    currency: str
    status: str = ACTIVE
    frozen_reason: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Movement:
    id: UUID
    wallet_id: UUID
    kind: str
    amount: Decimal  # above zero: money in
    balance: Decimal  # after it
    payment_id: UUID  # the payment in payments that moved it
    place_id: UUID | None = None  # where it was spent, or the place that gave it back
    description: str = ""
    created_at: datetime | None = None
    other_person_id: UUID | None = None  # who the money was sent to, or came from


@dataclass
class TopUp:
    id: UUID
    wallet_id: UUID
    amount: Decimal
    status: str = WAITING
    payment_id: UUID | None = None
    credited: Decimal = ZERO  # what reached the wallet, after any fee
    failure: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Withdrawal:
    id: UUID
    wallet_id: UUID
    amount: Decimal  # taken from the wallet
    phone: str  # one the person proved they hold
    network: str = ""
    status: str = WAITING
    payment_id: UUID | None = None  # the payout in payments
    received: Decimal = ZERO  # what the phone gets: the amount less the payout fee
    failure: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None
