"""A payment's record: money a place asked for, paid out, or gave back, and what became of it.

Every payment moves one amount, in one currency, between the place and one account (a phone number for mobile
money, an account number for a bank), through one provider. ``kind`` says which way: a charge brings money in,
a payout and a refund send it out. A refund names the charge it gives money back from.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

CHARGE, PAYOUT, REFUND = "charge", "payout", "refund"
KINDS = (CHARGE, PAYOUT, REFUND)
IN, OUT = "in", "out"

# pending: recorded, not yet with the provider; sent: the provider took it and its answer is awaited;
# expired: no answer came in time (a late answer still counts); succeeded and failed are final.
PENDING, SENT, SUCCEEDED, FAILED, EXPIRED = "pending", "sent", "succeeded", "failed", "expired"
STATUSES = (PENDING, SENT, SUCCEEDED, FAILED, EXPIRED)
OPEN = (PENDING, SENT)

MOBILE_MONEY, BANK, CARD = "mobile_money", "bank", "card"
WALLET = "wallet"  # money the payer keeps with the platform, paid by a provider whose money is in escrows
METHODS = (MOBILE_MONEY, BANK, CARD, WALLET)


@dataclass
class Payment:
    id: UUID
    container_id: UUID
    kind: str
    amount: Decimal
    currency: str
    method: str
    account: str  # the payer's or payee's number: a phone number for mobile money
    network: str = ""  # the mobile network or bank, such as "Airtel" or "CRDB"; empty when the provider knows
    account_name: str = ""  # the payee's name, for payouts
    provider: str = ""  # the plug-in name of the provider that carries it
    provider_ref: str = ""  # the provider's own id for it
    status: str = PENDING
    purpose: str = ""  # what a package takes it for, such as "finance.invoice"; empty when a person asked
    reference: str = ""  # the package's own id for what it is for, such as an invoice's id
    description: str = ""
    refund_of: UUID | None = None
    refunded: Decimal = field(default_factory=lambda: Decimal("0"))  # given back so far, for a charge
    fee: Decimal = field(default_factory=lambda: Decimal("0"))  # the platform's: out of a charge, or on top of a payout
    person: UUID | None = None  # who pays or is paid, when they are a person here
    created_by: UUID | None = None
    detail: str = ""  # why it failed, in the provider's words
    created_at: datetime | None = None
    sent_at: datetime | None = None
    settled_at: datetime | None = None
    check_until: datetime | None = None  # when to stop waiting for the provider's answer
    next_url: str = ""  # the provider's page where the payer pays, for a charge paid there
    test: bool = False  # a test payment: carried by a sandbox provider, no money moves, no fees, no ledger

    @property
    def direction(self) -> str:
        return IN if self.kind == CHARGE else OUT

    @property
    def open(self) -> bool:
        return self.status in OPEN

    @property
    def succeeded(self) -> bool:
        return self.status == SUCCEEDED
