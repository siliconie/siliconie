"""Incidents. Anyone at a place reports what happened: an injury, a near miss, damage, a spill. Staff investigate,
find the root cause, set actions with owners and due days, and close it once the actions are done. Some incidents
must be reported to the authorities; the incident says so and records when it was."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

KINDS = ("injury", "near_miss", "property_damage", "environmental", "dangerous_occurrence", "security",
         "ill_health", "other")
SEVERITIES = ("minor", "moderate", "serious", "major", "fatal")  # from least to worst
SERIOUS = ("serious", "major", "fatal")
ROLES = ("injured", "involved", "witness")
TREATMENTS = ("none", "first_aid", "clinic", "hospital", "died")
CAUSES = ("people", "equipment", "process", "environment", "materials", "management", "other")
REPORTED, INVESTIGATING, CLOSED = "reported", "investigating", "closed"


@dataclass
class Incident:
    id: UUID
    container_id: UUID
    number: str
    kind: str
    severity: str
    happened_at: datetime
    location: str
    description: str
    immediate_action: str = ""
    about: dict = field(default_factory=dict)  # {"kind", "id"}: a site, a vehicle, an event
    people: list = field(default_factory=list)  # [{"name", "person", "role", "injury", "treatment", "days_lost"}]
    photos: list = field(default_factory=list)
    reported_by: UUID | None = None
    reported_at: datetime | None = None
    status: str = REPORTED
    lead_id: UUID | None = None  # who investigates
    findings: str = ""
    root_cause: str = ""
    causes: str = ""
    actions: list = field(default_factory=list)  # [{"id", "title", "owner", "due_on", "done_at", "note"}]
    reportable: bool = False
    authority: str = ""  # who it was reported to
    authority_reference: str = ""
    authority_reported_on: date | None = None
    closed_by: UUID | None = None
    closed_at: datetime | None = None
