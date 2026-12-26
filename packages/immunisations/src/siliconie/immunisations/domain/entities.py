"""A place's vaccines with their schedule, the patients on it, and the doses given."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

GIVEN, VOIDED = "given", "voided"
SITES = ("left_arm", "right_arm", "left_thigh", "right_thigh", "oral", "other")
MIN_GAP_DAYS = 28  # the shortest time between two doses of one vaccine


@dataclass
class Vaccine:
    id: UUID
    container_id: UUID
    code: str  # BCG, OPV, PENTA...
    name: str
    weeks: list = field(default_factory=list)  # each dose's age in weeks, such as [6, 10, 14]
    active: bool = True


@dataclass
class Enrolment:
    """A patient on the place's schedule, so their doses are followed and they are reminded."""

    id: UUID
    container_id: UUID
    patient_id: UUID
    enrolled_by: UUID | None = None
    enrolled_at: datetime | None = None


@dataclass
class Dose:
    """A dose given. It never changes; one recorded in error is voided, saying why."""

    id: UUID
    container_id: UUID
    patient_id: UUID
    vaccine_id: UUID
    code: str
    dose: int  # 1 for the first
    given_on: date
    batch: str = ""
    site: str = "other"
    notes: str = ""
    status: str = GIVEN
    void_reason: str = ""
    by: UUID | None = None
    at: datetime | None = None
