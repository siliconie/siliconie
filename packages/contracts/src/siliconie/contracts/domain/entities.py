"""What contracts keeps: contracts, changes to them, certificates, and payments. Sums are without VAT."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0.00")

# Contracts
DRAFT, APPROVING, SENT, ACTIVE, COMPLETED, TERMINATED, CLOSED, CANCELLED = (
    "draft", "approving", "sent", "active", "completed", "terminated", "closed", "cancelled")
SIGNED = (ACTIVE, COMPLETED, TERMINATED, CLOSED)

# Changes
PROPOSED, OFFERED, AGREED, REFUSED, TAKEN_BACK = "proposed", "offered", "agreed", "refused", "taken_back"

# Certificates: also draft (the contractor prepares it) and approving
SUBMITTED, CERTIFIED = "submitted", "certified"
INTERIM, ADVANCE, FINAL = "interim", "advance", "final"

# Payments
MONEY, TAX = "money", "tax"

MAX_DOCUMENTS, MAX_DEDUCTIONS = 50, 30


@dataclass
class Contract:
    id: UUID
    container_id: UUID  # who has the work done
    title: str
    bill_id: UUID
    currency: str
    place_id: UUID | None = None  # the contractor: a place, or
    person_id: UUID | None = None  # a person as themself
    reference: str = ""
    description: str = ""
    source_type: str = ""  # what it came from, such as a tender's award
    source_id: str = ""
    version_id: UUID | None = None  # the bill as agreed, changes included
    offer_id: UUID | None = None  # the agreed rates, in boq
    sum: Decimal = ZERO
    # The terms
    vat_rate: Decimal = Decimal("18")
    retention_rate: Decimal = Decimal("10")
    retention_limit: Decimal = Decimal("5")  # of the contract's sum
    release_rate: Decimal = Decimal("50")  # of the retention, at completion
    advance_rate: Decimal = ZERO  # of the contract's sum as signed
    recovery_rate: Decimal = ZERO  # of the work done
    damages_per_day: Decimal = ZERO
    damages_limit: Decimal = Decimal("10")  # of the contract's sum
    payment_days: int = 28
    defects_days: int = 365
    remeasured: bool = False  # more may be measured than the bill has
    starts_on: date | None = None
    ends_on: date | None = None
    documents: list[UUID] = field(default_factory=list)
    status: str = DRAFT
    reason: str = ""  # why it was sent back, cancelled or terminated
    advance: Decimal = ZERO  # what the advance comes to, fixed when it is signed
    created_by: UUID | None = None
    created_at: datetime | None = None
    sent_at: datetime | None = None
    signed_by: UUID | None = None
    signed_at: datetime | None = None
    completed_on: date | None = None
    defects_until: date | None = None
    ended_on: date | None = None  # terminated
    finished_at: datetime | None = None


@dataclass
class Change:
    id: UUID
    contract_id: UUID
    container_id: UUID
    number: int
    title: str
    reason: str
    version_id: UUID | None = None  # the bill with the change; None when only time is added
    days: int = 0
    before: Decimal = ZERO
    after: Decimal = ZERO
    status: str = PROPOSED
    answer: str = ""  # why the contractor refused
    proposed_by: UUID | None = None
    created_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class Certificate:
    id: UUID
    contract_id: UUID
    container_id: UUID
    number: int
    kind: str = INTERIM
    status: str = DRAFT
    measurement_id: UUID | None = None  # in boq; an advance has none
    by_contractor: bool = False
    claimed: Decimal | None = None  # the work to date as the contractor claimed it
    claim: dict[str, str] = field(default_factory=dict)  # and its quantities, by line
    note: str = ""  # the contractor's
    documents: list[UUID] = field(default_factory=list)  # the contractor's
    valued_on: date | None = None
    damages: Decimal = ZERO  # to date
    deductions: list[dict[str, str]] = field(default_factory=list)  # {"title", "amount"}; below 0 gives back
    remarks: str = ""  # the valuer's, which the contractor reads
    reason: str = ""  # why it was sent back to the contractor
    statement: dict[str, str] = field(default_factory=dict)  # as it was certified
    payable: Decimal = ZERO
    paid: Decimal = ZERO  # over what is payable when a provider answers late for money it did take
    invoice_id: UUID | None = None  # the contractor's, in billing, once it was to be paid online
    due_on: date | None = None
    valued_by: UUID | None = None
    created_at: datetime | None = None
    submitted_at: datetime | None = None
    certified_at: datetime | None = None


@dataclass
class Payment:
    id: UUID
    contract_id: UUID
    certificate_id: UUID
    amount: Decimal
    paid_on: date
    kind: str = MONEY
    method: str = ""
    reference: str = ""
    recorded_by: UUID | None = None
    billed_id: UUID | None = None  # the same payment, in billing
    online: bool = False
    created_at: datetime | None = None
    void_reason: str = ""
    voided_by: UUID | None = None
    voided_at: datetime | None = None


@dataclass(frozen=True)
class Statement:
    """What a certificate comes to. All but the last five are to date."""

    stage: str  # active, completed or final: how much retention is held
    work: Decimal
    withheld: Decimal  # retention ever taken
    released: Decimal  # and given back
    advance: Decimal
    recovered: Decimal
    damages: Decimal
    deducted: Decimal
    to_date: Decimal
    before: Decimal  # certified before
    due: Decimal  # now; never below 0
    carried: Decimal  # below 0: what the next certificate starts with
    certified: Decimal  # before + due
    vat: Decimal
    payable: Decimal

    @property
    def held(self) -> Decimal:
        return self.withheld - self.released

    def kept(self) -> dict[str, str]:
        return {k: str(v) for k, v in self.__dict__.items()}

    @classmethod
    def read(cls, kept: dict[str, Any]) -> Statement:
        return cls(**{k: v if k == "stage" else Decimal(v) for k, v in kept.items()})
