"""Pregnancies, their antenatal contacts and how they ended: a delivery, with its babies, or a loss."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

ONGOING, DELIVERED, ENDED = "ongoing", "delivered", "ended"
ENDINGS = ("miscarriage", "ectopic", "termination", "transferred")
MODES = ("normal", "assisted", "caesarean")
WHERE = ("facility", "home", "on_the_way")
PRESENTATIONS = ("cephalic", "breech", "transverse", "unknown")
CONTACT_WEEKS = (12, 20, 26, 30, 34, 36, 38, 40)  # the WHO's eight antenatal contacts


@dataclass
class Pregnancy:
    id: UUID
    container_id: UUID
    number: str  # ANC-2026-00001
    patient_id: UUID
    lmp: date | None = None  # the first day of the last period
    edd: date | None = None  # the expected day of delivery
    gravida: int = 1  # pregnancies, this one included
    para: int = 0  # births before this one
    risks: list = field(default_factory=list)
    status: str = ONGOING
    opened_by: UUID | None = None
    opened_at: datetime | None = None
    delivery: dict = field(default_factory=dict)  # at, mode, where, blood loss, complications, babies, by
    ending: str = ""
    ended_on: date | None = None
    ending_note: str = ""


@dataclass
class Contact:
    """One antenatal contact: what was measured and found. It never changes."""

    id: UUID
    container_id: UUID
    pregnancy_id: UUID
    on: date
    weeks: int | None = None
    weight_kg: float | None = None
    systolic: int | None = None
    diastolic: int | None = None
    fundal_height_cm: int | None = None
    fetal_heart_rate: int | None = None
    presentation: str = "unknown"
    flags: list = field(default_factory=list)
    notes: str = ""
    next_due: date | None = None
    by: UUID | None = None
    at: datetime | None = None
