"""A health place's patients, and every time someone looked at or changed a patient's record."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

SEXES = ("female", "male", "other", "unknown")
SEVERITIES = ("mild", "moderate", "severe")
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
# What someone did with a record, kept in its access log.
VIEWED, CHANGED, REGISTERED, LINKED, EXPORTED, ARCHIVED = ("viewed", "changed", "registered", "linked", "exported",
                                                           "archived")


@dataclass
class Patient:
    id: UUID
    container_id: UUID
    number: str  # the clinic's own number, such as P-000123: kept exactly as given
    name: str
    sex: str = "unknown"
    date_of_birth: date | None = None
    phone: str = ""
    email: str = ""
    address: str = ""
    national_id: str = ""
    person_id: UUID | None = None  # their own account, when they have one: then they see their record
    next_of_kin: list[dict] = field(default_factory=list)  # [{"name", "relation", "phone"}]
    # Clinical: only clinical staff and the patient see these.
    blood_group: str = ""
    allergies: list[dict] = field(default_factory=list)  # [{"substance", "reaction", "severity"}]
    conditions: list[dict] = field(default_factory=list)  # [{"name", "code" (ICD-10), "since", "note"}]
    notes: str = ""
    active: bool = True
    created_by: UUID | None = None
    created_at: datetime | None = None
    changed_at: datetime | None = None


@dataclass
class Access:
    id: UUID
    container_id: UUID
    patient_id: UUID
    by: UUID | None
    what: str
    at: datetime
    note: str = ""  # which part, such as "allergies"; never the record's contents
