"""A patient's visit: queued at reception, triaged with vital signs, seen by a clinician who writes notes and
diagnoses, then discharged. Closed notes never change; an addendum is added instead."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

KINDS = ("outpatient", "emergency", "admission", "follow_up")
WAITING, TRIAGED, SEEING, CLOSED, CANCELLED = "waiting", "triaged", "seeing", "closed", "cancelled"
STATUSES = (WAITING, TRIAGED, SEEING, CLOSED, CANCELLED)
OPEN = (WAITING, TRIAGED, SEEING)
PRIORITIES = ("emergency", "urgent", "standard")  # the queue is in this order, then by arrival
OUTCOMES = ("home", "referred", "admitted", "died", "left")

# Vital signs and the range a person can have (beyond it is a typing mistake), and what counts as abnormal.
VITALS = {
    "temperature": (30, 45, (36.0, 37.9)),  # °C
    "pulse": (20, 250, (50, 100)),  # beats a minute
    "systolic": (50, 260, (90, 139)),  # mmHg
    "diastolic": (30, 160, (60, 89)),
    "respiration": (4, 80, (12, 20)),  # breaths a minute
    "spo2": (50, 100, (95, 100)),  # %
    "weight": (0.3, 400, None),  # kg
    "height": (20, 250, None),  # cm
    "glucose": (1, 40, (3.9, 7.8)),  # mmol/L
    "pain": (0, 10, (0, 3)),
}


@dataclass
class Visit:
    id: UUID
    container_id: UUID
    number: str  # V-2026-00001
    patient_id: UUID
    kind: str = "outpatient"
    status: str = WAITING
    priority: str = "standard"
    complaint: str = ""  # why they came, in their words
    booking_id: UUID | None = None  # the booking it came from, when there was one
    arrived_at: datetime | None = None
    started_by: UUID | None = None
    vitals: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)  # vitals out of the normal range, such as "temperature high"
    triaged_by: UUID | None = None
    triaged_at: datetime | None = None
    clinician_id: UUID | None = None
    seen_at: datetime | None = None
    history: str = ""
    examination: str = ""
    plan: str = ""
    diagnoses: list = field(default_factory=list)  # [{"code", "name", "primary"}]
    addenda: list = field(default_factory=list)  # [{"by", "at", "text"}]
    outcome: str = ""
    outcome_note: str = ""
    closed_at: datetime | None = None
    reason: str = ""  # why it was cancelled
