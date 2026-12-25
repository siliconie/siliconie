"""Patients (``manage``): reception registers and finds patients; clinical staff open records, change the clinical
part and see who looked. Every look at or change to a record is logged."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import records
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
REGISTER, CLINICAL, ADMIN = "patients.register", "patients.clinical", "patients.manage"
PERMISSIONS = [REGISTER, CLINICAL, ADMIN]


@dataclass
class Find:
    q: str = ""
    archived: bool = False


@query("patients.patient.find", permission=REGISTER, audiences=MANAGE)
def patient_find(ctx: Context, data: Find) -> dict[str, Any]:
    """Find patients by name, number, phone or national ID; their clinical record stays closed."""
    with refusals():
        return {"items": [shapes.patient(p) for p in records.find(ctx, data.q, archived=data.archived)]}


@dataclass
class Register:
    name: str
    number: str = ""  # the clinic's own; none: given the next P-000001
    sex: str = "unknown"
    date_of_birth: date | None = None
    phone: str = ""
    email: str = ""
    address: str = ""
    national_id: str = ""
    next_of_kin: list[dict] = field(default_factory=list)


@command("patients.patient.register", permission=REGISTER, audiences=MANAGE)
def patient_register(ctx: Context, data: Register) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in records.DETAILS}
        return shapes.patient(records.register(ctx, {**given, "number": data.number}))


@dataclass
class Change:
    id: UUID
    name: str | None = None
    sex: str | None = None
    date_of_birth: date | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    national_id: str | None = None
    next_of_kin: list[dict] | None = None


@command("patients.patient.change", permission=REGISTER, audiences=MANAGE)
def patient_change(ctx: Context, data: Change) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in records.DETAILS if getattr(data, k) is not None}
        return shapes.patient(records.change(ctx, data.id, given))


@dataclass
class One:
    id: UUID


@query("patients.record.open", permission=CLINICAL, audiences=MANAGE)
def record_open(ctx: Context, data: One) -> dict[str, Any]:
    """A patient's whole record. The look is logged with who looked."""
    with refusals():
        return shapes.patient(records.open_record(ctx, data.id), clinical=True)


@dataclass
class Clinical:
    id: UUID
    blood_group: str | None = None
    allergies: list[dict] | None = None  # [{"substance", "reaction", "severity": mild|moderate|severe}]
    conditions: list[dict] | None = None  # [{"name", "code" (ICD-10), "since", "note"}]
    notes: str | None = None


@command("patients.record.set", permission=CLINICAL, audiences=MANAGE)
def record_set(ctx: Context, data: Clinical) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in records.CLINICAL if getattr(data, k) is not None}
        return shapes.patient(records.set_clinical(ctx, data.id, given), clinical=True)


@query("patients.record.accesses", permission=ADMIN, audiences=MANAGE)
def record_accesses(ctx: Context, data: One) -> dict[str, Any]:
    """Who looked at or changed a patient's record, newest first."""
    with refusals():
        return {"items": [shapes.access(a) for a in records.accesses(ctx, data.id)]}


@dataclass
class Link:
    id: UUID
    person: UUID | None = None  # none: unlink


@command("patients.patient.link", permission=REGISTER, audiences=MANAGE)
def patient_link(ctx: Context, data: Link) -> dict[str, Any]:
    """Link a record to the patient's own account, so they can see it."""
    with refusals():
        return shapes.patient(records.link(ctx, data.id, data.person))


@dataclass
class Archive:
    id: UUID
    undo: bool = False


@command("patients.patient.archive", permission=ADMIN, audiences=MANAGE)
def patient_archive(ctx: Context, data: Archive) -> dict[str, Any]:
    with refusals():
        return shapes.patient(records.archive(ctx, data.id, data.undo))


OPERATIONS = [patient_find, patient_register, patient_change, record_open, record_set, record_accesses,
              patient_link, patient_archive]
