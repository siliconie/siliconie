"""Visits (``manage``): reception starts visits and sees the queue; nurses triage; clinicians see patients,
write notes and diagnoses and discharge them."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import visiting
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
RECEPTION, TRIAGE, CLINICAL = "visits.reception", "visits.triage", "visits.clinical"
PERMISSIONS = [RECEPTION, TRIAGE, CLINICAL]


@dataclass
class Start:
    patient: UUID | None = None  # none: the patient record of whoever made the booking
    kind: str = "outpatient"  # outpatient, emergency, admission or follow_up
    priority: str = "standard"  # emergency, urgent or standard
    complaint: str = ""
    booking: UUID | None = None


@command("visits.visit.start", permission=RECEPTION, audiences=MANAGE)
def visit_start(ctx: Context, data: Start) -> dict[str, Any]:
    with refusals():
        return shapes.visit(visiting.start(ctx, data.patient, {"kind": data.kind, "priority": data.priority,
                                                               "complaint": data.complaint,
                                                               "booking": data.booking}), notes=False)


@dataclass
class Nothing:
    pass


@query("visits.queue", permission=RECEPTION, audiences=MANAGE)
def visit_queue(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Who is waiting: emergencies first, then urgent, then by arrival."""
    return {"items": [shapes.visit(v, notes=False) for v in visiting.queue(ctx)]}


@dataclass
class Triage:
    id: UUID
    vitals: dict = field(default_factory=dict)  # temperature, pulse, systolic, diastolic, respiration, spo2, ...
    priority: str | None = None


@command("visits.visit.triage", permission=TRIAGE, audiences=MANAGE)
def visit_triage(ctx: Context, data: Triage) -> dict[str, Any]:
    with refusals():
        return shapes.visit(visiting.triage(ctx, data.id, data.vitals, data.priority))


@dataclass
class One:
    id: UUID


@command("visits.visit.call", permission=CLINICAL, audiences=MANAGE)
def visit_call(ctx: Context, data: One) -> dict[str, Any]:
    """Take the patient in: the visit is the caller's until it closes."""
    with refusals():
        return shapes.visit(visiting.call(ctx, data.id))


@dataclass
class Write:
    id: UUID
    complaint: str | None = None
    history: str | None = None
    examination: str | None = None
    plan: str | None = None
    diagnoses: list[dict] | None = None  # [{"code" (ICD-10), "name", "primary"}]


@command("visits.visit.write", permission=CLINICAL, audiences=MANAGE)
def visit_write(ctx: Context, data: Write) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in ("complaint", "history", "examination", "plan", "diagnoses")
                 if getattr(data, k) is not None}
        return shapes.visit(visiting.write(ctx, data.id, given))


@dataclass
class Close:
    id: UUID
    outcome: str  # home, referred, admitted, died or left
    note: str = ""


@command("visits.visit.close", permission=CLINICAL, audiences=MANAGE)
def visit_close(ctx: Context, data: Close) -> dict[str, Any]:
    with refusals():
        return shapes.visit(visiting.close(ctx, data.id, data.outcome, data.note))


@dataclass
class Addendum:
    id: UUID
    text: str


@command("visits.visit.addendum", permission=CLINICAL, audiences=MANAGE)
def visit_addendum(ctx: Context, data: Addendum) -> dict[str, Any]:
    """Add to a closed visit's notes; what was written stays."""
    with refusals():
        return shapes.visit(visiting.addendum(ctx, data.id, data.text))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("visits.visit.cancel", permission=RECEPTION, audiences=MANAGE)
def visit_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.visit(visiting.cancel(ctx, data.id, data.reason), notes=False)


@query("visits.visit.show", permission=CLINICAL, audiences=MANAGE)
def visit_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.visit(visiting.show(ctx, data.id))


@dataclass
class Patient:
    patient: UUID


@query("visits.history", permission=CLINICAL, audiences=MANAGE)
def visit_history(ctx: Context, data: Patient) -> dict[str, Any]:
    """A patient's visits here, newest first."""
    with refusals():
        return {"items": [shapes.visit(v) for v in visiting.history(ctx, data.patient)]}


OPERATIONS = [visit_start, visit_queue, visit_triage, visit_call, visit_write, visit_close, visit_addendum,
              visit_cancel, visit_show, visit_history]
