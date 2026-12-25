"""Remittances. The RECEIVING place owns the rules ("places under us send 10% of their tithes"). Each place below
prepares one remittance per receiving place per month: a line per rule, its income on the rule's basis times the
rule's percent, totals only. It pays outside the system (or however it likes) and records the payment: submitted.
The receiving place confirms what arrived, or disputes it with a reason, which sends it back to be recalculated.

    draft --submit--> submitted --confirm--> confirmed
      ^                   |
      +--recalculate-- disputed <--dispute--+      (draft, submitted and disputed can be cancelled)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

CHILDREN, DESCENDANTS = "children", "descendants"
DRAFT, SUBMITTED, CONFIRMED, DISPUTED, CANCELLED = "draft", "submitted", "confirmed", "disputed", "cancelled"
OPEN = (DRAFT, SUBMITTED, DISPUTED)
METHODS = ("cash", "mobile_money", "bank_transfer", "cheque", "other")
MOST_RULES = 50


@dataclass
class Rule:
    id: UUID
    container_id: UUID  # the receiving place
    name: str
    basis: str  # whose income it reads, such as giving.category
    basis_value: str  # which part of it, such as tithe
    percent: Decimal
    effective_from: date
    applies_to: str = CHILDREN
    effective_to: date | None = None
    due_days: int = 15
    active: bool = True
    note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None

    def applies(self, month_start: date, month_end: date) -> bool:
        return (self.active and self.effective_from <= month_end
                and (self.effective_to is None or self.effective_to >= month_start))


@dataclass
class Remittance:
    id: UUID
    container_id: UUID  # the sending place
    recipient_id: UUID
    month: date  # its first day
    currency: str
    total_due: Decimal
    due_on: date
    status: str = DRAFT
    lines: list[dict] = field(default_factory=list)
    prepared_by: UUID | None = None
    created_at: datetime | None = None
    submitted_at: datetime | None = None
    submitted_by: UUID | None = None
    paid_amount: Decimal | None = None
    paid_on: date | None = None
    method: str = ""
    reference: str = ""
    submit_note: str = ""
    received_amount: Decimal | None = None
    responded_at: datetime | None = None
    responded_by: UUID | None = None
    response_note: str = ""
