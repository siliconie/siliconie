"""A place's lab tests, and orders for them from a visit: the sample is taken, results are entered, a second
person checks them, and they are released to the clinician and the patient."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

SAMPLES = ("blood", "urine", "stool", "sputum", "swab", "csf", "tissue", "other")
NUMBER, TEXT = "number", "text"  # what a result is: a value against a range, or words (positive, negative...)
ORDERED, COLLECTED, RESULTED, RELEASED, CANCELLED = "ordered", "collected", "resulted", "released", "cancelled"
STATUSES = (ORDERED, COLLECTED, RESULTED, RELEASED, CANCELLED)


@dataclass
class Test:
    id: UUID
    container_id: UUID
    code: str  # the lab's own, such as FBC or MRDT
    name: str
    sample: str = "blood"
    kind: str = NUMBER
    unit: str = ""
    low: float | None = None  # the normal range, for a number
    high: float | None = None
    critical_low: float | None = None  # beyond these the clinician is told at once
    critical_high: float | None = None
    answers: list = field(default_factory=list)  # for words: the allowed answers, such as ["positive", "negative"]
    abnormal: list = field(default_factory=list)  # which of those answers are flagged
    active: bool = True


@dataclass
class Order:
    id: UUID
    container_id: UUID
    number: str  # LAB-2026-00001
    visit_id: UUID
    patient_id: UUID
    ordered_by: UUID
    items: list = field(default_factory=list)  # a copy of each test as ordered, with its result
    status: str = ORDERED
    urgent: bool = False
    note: str = ""
    created_at: datetime | None = None
    sample_number: str = ""
    collected_by: UUID | None = None
    collected_at: datetime | None = None
    resulted_by: UUID | None = None
    resulted_at: datetime | None = None
    released_by: UUID | None = None
    released_at: datetime | None = None
    reason: str = ""
