"""Operating theatres, and operations booked on their lists with the safety checklist and the record."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

URGENCIES = ("elective", "urgent", "emergency")
ANAESTHESIA = ("general", "spinal", "epidural", "regional", "local", "sedation")
BOOKED, CHECKED_IN, IN_THEATRE, FINISHED, CANCELLED = "booked", "checked_in", "in_theatre", "finished", "cancelled"
OPEN = (BOOKED, CHECKED_IN, IN_THEATRE)

# The surgical safety checklist, after the WHO's: what is checked before anaesthesia (sign in), before the first cut
# (time out) and before the patient leaves (sign out). Each item is answered yes, or n/a where it may not apply.
CHECKLIST = {
    "sign_in": {"identity_confirmed": False, "site_marked": True, "consent_signed": False,
                "anaesthesia_check_done": False, "pulse_oximeter_working": False, "allergies_known": False,
                "airway_risk_assessed": False, "blood_loss_risk_assessed": False},
    "time_out": {"team_introduced": False, "patient_procedure_site_confirmed": False, "antibiotics_given": True,
                 "critical_events_reviewed": False, "imaging_displayed": True},
    "sign_out": {"procedure_recorded": False, "counts_correct": False, "specimens_labelled": True,
                 "equipment_problems_addressed": False, "recovery_plan_agreed": False},
}  # item: whether n/a is allowed


@dataclass
class Room:
    id: UUID
    container_id: UUID
    name: str
    active: bool = True


@dataclass
class Operation:
    id: UUID
    container_id: UUID
    number: str  # OP-2026-00001
    visit_id: UUID
    patient_id: UUID
    room_id: UUID
    procedure: str
    code: str = ""
    urgency: str = "elective"
    scheduled_at: datetime | None = None
    minutes: int = 60
    surgeon_id: UUID | None = None
    anaesthetist_id: UUID | None = None
    status: str = BOOKED
    checks: dict = field(default_factory=dict)  # phase: {"answers", "by", "at"}
    booked_by: UUID | None = None
    booked_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    record: dict = field(default_factory=dict)  # anaesthesia, performed, findings, complications, blood loss...
    addenda: list = field(default_factory=list)  # [{"note", "by", "at"}]
    cancel_reason: str = ""
