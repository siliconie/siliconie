"""Wards, their beds, admissions (with their moves) and ward rounds."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

KINDS = ("general", "maternity", "paediatric", "surgical", "icu", "isolation", "private")
SEXES = ("any", "female", "male")
FREE, OCCUPIED, CLEANING, CLOSED = "free", "occupied", "cleaning", "closed"
BED_STATUSES = (FREE, OCCUPIED, CLEANING, CLOSED)
ADMITTED, DISCHARGED, CANCELLED = "admitted", "discharged", "cancelled"
OUTCOMES = ("home", "referred", "died", "left")


@dataclass
class Ward:
    id: UUID
    container_id: UUID
    name: str
    kind: str = "general"
    sex: str = "any"  # who it takes: any, female or male
    nightly: Decimal = Decimal("0.00")  # what a night in one of its beds costs
    currency: str = "TZS"
    active: bool = True


@dataclass
class Bed:
    id: UUID
    container_id: UUID
    ward_id: UUID
    label: str
    status: str = FREE
    admission_id: UUID | None = None


@dataclass
class Admission:
    id: UUID
    container_id: UUID
    number: str  # ADM-2026-00001
    visit_id: UUID
    patient_id: UUID
    ward_id: UUID
    bed_id: UUID
    reason: str = ""
    consultant_id: UUID | None = None
    status: str = ADMITTED
    moves: list = field(default_factory=list)  # [{"ward", "bed", "at", "by", "reason"}]: the first is the admission
    admitted_by: UUID | None = None
    admitted_at: datetime | None = None
    discharged_by: UUID | None = None
    discharged_at: datetime | None = None  # also when it was cancelled
    outcome: str = ""
    summary: str = ""
    cancel_reason: str = ""


@dataclass
class Round:
    """A ward round's note on an admission. It never changes."""

    id: UUID
    container_id: UUID
    admission_id: UUID
    note: str
    plan: str = ""
    by: UUID | None = None
    at: datetime | None = None
