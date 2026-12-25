"""Health insurance at a place: the schemes it takes, each patient's cover, and claims for a visit's costs."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

KINDS = ("public", "private", "employer", "community")
DRAFT, SUBMITTED, APPROVED, PARTLY, REJECTED, PAID = ("draft", "submitted", "approved", "partly_approved",
                                                      "rejected", "paid")
STATUSES = (DRAFT, SUBMITTED, APPROVED, PARTLY, REJECTED, PAID)


@dataclass
class Scheme:
    id: UUID
    container_id: UUID
    name: str  # such as NHIF, or a private insurer
    kind: str = "private"
    code: str = ""
    contact: str = ""
    currency: str = "TZS"
    active: bool = True


@dataclass
class Cover:
    id: UUID
    container_id: UUID
    patient_id: UUID
    scheme_id: UUID
    member_number: str
    holder: str = ""  # the principal member, when the patient is a dependant
    valid_from: date | None = None
    valid_to: date | None = None
    active: bool = True


@dataclass
class Claim:
    id: UUID
    container_id: UUID
    number: str  # CLM-2026-00001
    visit_id: UUID
    patient_id: UUID
    cover_id: UUID
    scheme_id: UUID
    currency: str
    items: list = field(default_factory=list)  # [{"description", "code", "quantity", "amount"}]
    total: Decimal = Decimal("0.00")
    status: str = DRAFT
    approved: Decimal | None = None
    decision_note: str = ""
    reference: str = ""  # the scheme's reference when it decides or pays
    created_by: UUID | None = None
    created_at: datetime | None = None
    submitted_at: datetime | None = None
    decided_at: datetime | None = None
    paid_at: datetime | None = None
    paid_reference: str = ""
