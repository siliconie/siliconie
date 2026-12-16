"""What claims keeps. A claim is about something of another package's (``subject_type``, ``subject_id``, such as a
shipment), made against the place that answers for it, by a person or for a place (a shop claiming from its
carrier). It says what went wrong (lost, damaged, late, other), asks an amount, and may hold evidence files. The
place decides: approves (as much as asked, or less) or rejects, saying why. A place's approved claim is settled
between the two places (settlement); a person's is paid by the place directly, which records it (``paid_at``)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

LOST, DAMAGED, LATE, OTHER = "lost", "damaged", "late", "other"
KINDS = (LOST, DAMAGED, LATE, OTHER)
OPEN, APPROVED, REJECTED = "open", "approved", "rejected"
PERSON, PLACE = "person", "place"  # who claims: the person themself, or the place they act for


@dataclass
class Claim:
    id: UUID
    container_id: UUID  # the place it is against
    subject_type: str
    subject_id: str
    kind: str
    amount: Decimal
    currency: str
    subject_label: str = ""  # how people know the thing, such as its tracking code, as it was when filed
    claimant_person: UUID | None = None
    claimant_place: UUID | None = None
    description: str = ""
    files: list[str] = field(default_factory=list)
    status: str = OPEN
    approved_amount: Decimal | None = None
    decision: str = ""
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    paid_at: datetime | None = None  # when the place paid a person what it approved
    paid_reference: str = ""  # the payment's own reference, such as a mobile money receipt
    paid_by: UUID | None = None
    created_at: datetime | None = None
