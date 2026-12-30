"""The ledger: the money the platform holds, and for whom.

When the platform holds a place's money (the place is in custody), a payment the place takes lands in the
platform's account at the provider, and the ledger credits it to the place's balance; a payout or refund draws
on that balance. Every movement is a posting: lines on accounts, in one currency, that add up to zero. A
positive line credits an account, a negative one debits it. A posting is written once, under its key: written
again with the same key it answers the first one.

Accounts by kind:

- ``held``: what the platform holds for a place. Never below zero.
- ``provider``: the platform's account at a provider, seen from the ledger: what the provider holds for us is the
  float, ``-balance``. Never above zero: a payout can only draw on float that is there.
- ``treasury``: money outside every provider, such as the platform's bank account; like a provider's, what it
  holds is ``-balance``. Either sign.
- ``suspense``: money taken in that could not be credited, waiting for someone to decide. Never below zero.
- ``fees``: what the platform earned. Never below zero.
- ``escrow``: a place's money another package set aside under a name, such as the contributions to one Pay For
  Me request, until it lets it go back to the place's balance. Never below zero.

A frozen account takes nothing in and lets nothing out; a closed one is gone for good.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from .errors import Rejected

HELD, PROVIDER, TREASURY, SUSPENSE, FEES, ESCROW = "held", "provider", "treasury", "suspense", "fees", "escrow"
KINDS = (HELD, PROVIDER, TREASURY, SUSPENSE, FEES, ESCROW)
ACTIVE, FROZEN, CLOSED = "active", "frozen", "closed"
ACCOUNT_STATUSES = (ACTIVE, FROZEN, CLOSED)

# Postings by what they record.
PAYMENT, PAYOUT, RETURN, HOLD, RELEASE = "payment", "payout", "return", "hold", "release"
FUND, WITHDRAW, MOVE, TRANSFER, REVERSAL = "fund", "withdraw", "move", "transfer", "reversal"
SET_ASIDE, LET_GO = "set_aside", "let_go"  # into escrow, and out of it
OPENING = "opening"  # a balance a place brought from another system, already at a provider
BY_HAND = "by_hand"  # a payout staff made outside the platform, such as in a provider's dashboard
ADJUST = "adjust"  # staff put money on a place's balance, or took it off, against the treasury, with a reason
POSTING_KINDS = (PAYMENT, PAYOUT, RETURN, HOLD, RELEASE, FUND, WITHDRAW, MOVE, TRANSFER, REVERSAL, SET_ASIDE,
                 LET_GO, OPENING, BY_HAND, ADJUST)
REVERSIBLE = (FUND, WITHDRAW, MOVE, TRANSFER, RELEASE, OPENING)  # payments' own postings follow their payments instead

ZERO = Decimal("0")


@dataclass
class Account:
    id: UUID
    key: str  # what names it: held:<place>:TZS, provider:azampay:TZS, fees:TZS…
    kind: str
    currency: str
    container_id: UUID  # the place it is for; the platform's root for the platform's own
    provider: str = ""  # for a provider account: the provider's plug-in name
    balance: Decimal = ZERO
    status: str = ACTIVE
    created_at: datetime | None = None

    @property
    def holds(self) -> Decimal:
        """For a provider or the treasury: the money it holds for the platform (a provider's is its float)."""
        return -self.balance


@dataclass
class Line:
    account_id: UUID
    amount: Decimal  # positive credits, negative debits
    balance_after: Decimal = ZERO


@dataclass
class Posting:
    id: UUID
    key: str
    kind: str
    currency: str
    lines: list[Line]
    container_id: UUID | None = None  # the place it concerns, if one
    payment_id: UUID | None = None
    reverses: UUID | None = None
    reference: str = ""  # outside the ledger, such as a bank slip's number
    memo: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    reversed_by: UUID | None = None


@dataclass
class Entry:
    """A line of an account's statement: the line's own id (which pages a statement), its posting, the line."""

    id: int
    posting: Posting
    line: Line


def held_key(place: UUID, currency: str) -> str:
    return f"held:{place}:{currency}"


def escrow_key(name: str, currency: str) -> str:
    return f"escrow:{name}:{currency}"


def provider_key(provider: str, currency: str) -> str:
    return f"provider:{provider}:{currency}"


def platform_key(kind: str, currency: str) -> str:
    return f"{kind}:{currency}"


def check_lines(lines: list[tuple[Account, Decimal]], currency: str) -> None:
    """A posting's lines: two or more, none zero, all in its currency, adding up to zero."""
    if len(lines) < 2 or any(amount == ZERO for _, amount in lines):
        raise Rejected("amount", "invalid_amount")
    if any(account.currency != currency for account, _ in lines):
        raise Rejected("currency", "currency_mismatch")
    if sum((amount for _, amount in lines), ZERO) != ZERO:
        raise Rejected("amount", "unbalanced_posting")


def check_movement(account: Account, amount: Decimal) -> Decimal:
    """The account's balance once ``amount`` is posted to it; refused when the account may not move or the
    balance would break its kind's limit."""
    if account.status == CLOSED:
        raise Rejected("account", "account_closed")
    if account.status == FROZEN:
        raise Rejected("account", "account_frozen")
    after = account.balance + amount
    if account.kind in (HELD, SUSPENSE, FEES, ESCROW) and after < ZERO:
        raise Rejected("amount", "insufficient_balance")
    if account.kind == PROVIDER and after > ZERO:
        raise Rejected("amount", "insufficient_float")
    return after


def accepts_credit(account: Account) -> bool:
    return account.status == ACTIVE


def reversed_lines(posting: Posting) -> list[tuple[UUID, Decimal]]:
    return [(line.account_id, -line.amount) for line in posting.lines]


def same(posting: Posting, kind: str, lines: list[tuple[Account, Decimal]]) -> bool:
    """Whether a posting already written under a key is the one asked for again."""
    mine = sorted((str(a.id), amount) for a, amount in lines)
    theirs = sorted((str(line.account_id), line.amount) for line in posting.lines)
    return posting.kind == kind and mine == theirs
