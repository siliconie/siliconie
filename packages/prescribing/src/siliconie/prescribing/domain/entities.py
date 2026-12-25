"""Prescriptions: medicines a clinician orders at a visit, which the pharmacy hands out, all at once or in parts."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

ISSUED, PART, DISPENSED, CANCELLED = "issued", "part_dispensed", "dispensed", "cancelled"
STATUSES = (ISSUED, PART, DISPENSED, CANCELLED)
ROUTES = ("oral", "topical", "injection", "inhaled", "drops", "rectal", "other")
FORMS = ("tablet", "capsule", "syrup", "suspension", "injection", "cream", "ointment", "drops", "inhaler",
         "sachet", "other")


@dataclass
class Prescription:
    id: UUID
    container_id: UUID
    number: str  # RX-2026-00001
    visit_id: UUID
    patient_id: UUID
    prescriber_id: UUID
    items: list = field(default_factory=list)  # see rules.items: medicine, dose, how often, days, quantity...
    status: str = ISSUED
    allergy_override: str = ""  # why it was written despite an allergy on record
    note: str = ""
    created_at: datetime | None = None
    dispensings: list = field(default_factory=list)  # [{"by", "at", "lines": [{"item", "quantity"}]}]
    reason: str = ""  # why it was cancelled
    cancelled_at: datetime | None = None
