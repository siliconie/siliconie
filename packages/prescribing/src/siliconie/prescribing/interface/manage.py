"""Prescribing (``manage``): clinicians write prescriptions at the visit they are seeing; the pharmacy hands them
out."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import prescribing
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
PRESCRIBE, DISPENSE = "prescribing.prescribe", "prescribing.dispense"
PERMISSIONS = [PRESCRIBE, DISPENSE]


@dataclass
class Check:
    visit: UUID
    medicines: list[str] = field(default_factory=list)


@query("prescribing.allergies.check", permission=PRESCRIBE, audiences=MANAGE)
def allergies_check(ctx: Context, data: Check) -> dict[str, Any]:
    """Which allergies on the patient's record these medicines match, before writing them."""
    with refusals():
        return {"matches": prescribing.clashes(ctx, data.visit, data.medicines)}


@dataclass
class Write:
    visit: UUID
    items: list[dict] = field(default_factory=list)
    override: str = ""  # why to go ahead when a medicine matches an allergy on record
    note: str = ""


@command("prescribing.prescription.write", permission=PRESCRIBE, audiences=MANAGE)
def prescription_write(ctx: Context, data: Write) -> dict[str, Any]:
    """Write a prescription at the visit one is seeing. Each item: medicine, strength, form, per_dose, route,
    times_a_day, days, quantity (worked out for tablets when left out), instructions, variant (inventory)."""
    with refusals():
        return shapes.prescription(prescribing.write(ctx, data.visit, data.items, override=data.override,
                                                     note=data.note))


@dataclass
class Nothing:
    pass


@query("prescribing.waiting", permission=DISPENSE, audiences=MANAGE)
def prescription_waiting(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Prescriptions with medicines still to hand out, oldest first."""
    return {"items": [shapes.prescription(p) for p in prescribing.waiting(ctx)]}


@dataclass
class Dispense:
    id: UUID
    lines: list[dict] = field(default_factory=list)  # [{"item": 0, "quantity": "10"}]


@command("prescribing.prescription.dispense", permission=DISPENSE, audiences=MANAGE)
def prescription_dispense(ctx: Context, data: Dispense) -> dict[str, Any]:
    with refusals():
        return shapes.prescription(prescribing.dispense(ctx, data.id, data.lines))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("prescribing.prescription.cancel", permission=PRESCRIBE, audiences=MANAGE)
def prescription_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.prescription(prescribing.cancel(ctx, data.id, data.reason))


@dataclass
class One:
    id: UUID


@query("prescribing.prescription.show", permission=DISPENSE, audiences=MANAGE)
def prescription_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.prescription(prescribing.show(ctx, data.id))


@dataclass
class Patient:
    patient: UUID


@query("prescribing.history", permission=PRESCRIBE, audiences=MANAGE)
def prescription_history(ctx: Context, data: Patient) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.prescription(p) for p in prescribing.of_patient(ctx, data.patient)]}


OPERATIONS = [allergies_check, prescription_write, prescription_waiting, prescription_dispense, prescription_cancel,
              prescription_show, prescription_history]
