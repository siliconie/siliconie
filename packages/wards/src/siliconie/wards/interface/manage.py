"""Wards (``manage``): the place keeps its wards and beds; clinicians and nurses admit patients from a visit, move
them, write ward rounds and discharge them; the board and census show who is where."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import admitting
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, ADMIT, SETUP = "wards.read", "wards.admit", "wards.setup"
PERMISSIONS = [READ, ADMIT, SETUP]
WARD_FIELDS = ("name", "kind", "sex", "nightly", "currency", "active")


@dataclass
class WardSet:
    id: UUID | None = None  # none: a new ward
    name: str | None = None
    kind: str | None = None  # general, maternity, paediatric, surgical, icu, isolation or private
    sex: str | None = None  # who it takes: any, female or male
    nightly: Decimal | None = None  # what a night in one of its beds costs
    currency: str | None = None
    active: bool | None = None


@command("wards.ward.set", permission=SETUP, audiences=MANAGE)
def ward_set(ctx: Context, data: WardSet) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in WARD_FIELDS if getattr(data, k) is not None}
        return shapes.ward(admitting.set_ward(ctx, data.id, given))


@dataclass
class Nothing:
    pass


@query("wards.ward.list", permission=READ, audiences=MANAGE)
def ward_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.ward(w, store().beds.of_ward(w.id)) for w in store().wards.of(ctx.container.id)]}


@dataclass
class BedAdd:
    ward: UUID
    labels: list[str]


@command("wards.bed.add", permission=SETUP, audiences=MANAGE)
def bed_add(ctx: Context, data: BedAdd) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.bed(b) for b in admitting.add_beds(ctx, data.ward, data.labels)]}


@dataclass
class BedStatus:
    id: UUID
    status: str  # free, cleaning or closed


@command("wards.bed.status", permission=ADMIT, audiences=MANAGE)
def bed_status(ctx: Context, data: BedStatus) -> dict[str, Any]:
    with refusals():
        return shapes.bed(admitting.set_bed(ctx, data.id, data.status))


@dataclass
class Admit:
    visit: UUID
    bed: UUID
    reason: str
    consultant: UUID | None = None


@command("wards.admission.admit", permission=ADMIT, audiences=MANAGE)
def admission_admit(ctx: Context, data: Admit) -> dict[str, Any]:
    with refusals():
        return shapes.admission(admitting.admit(ctx, data.visit, data.bed, data.reason, data.consultant))


@dataclass
class Move:
    id: UUID
    bed: UUID
    reason: str = ""


@command("wards.admission.move", permission=ADMIT, audiences=MANAGE)
def admission_move(ctx: Context, data: Move) -> dict[str, Any]:
    with refusals():
        return shapes.admission(admitting.move(ctx, data.id, data.bed, data.reason))


@dataclass
class RoundAdd:
    id: UUID
    note: str
    plan: str = ""


@command("wards.admission.round", permission=ADMIT, audiences=MANAGE)
def admission_round(ctx: Context, data: RoundAdd) -> dict[str, Any]:
    with refusals():
        return shapes.round_(admitting.add_round(ctx, data.id, data.note, data.plan))


@dataclass
class Discharge:
    id: UUID
    outcome: str  # home, referred, died or left
    summary: str


@command("wards.admission.discharge", permission=ADMIT, audiences=MANAGE)
def admission_discharge(ctx: Context, data: Discharge) -> dict[str, Any]:
    with refusals():
        a = admitting.discharge(ctx, data.id, data.outcome, data.summary)
        return {**shapes.admission(a), "charges": admitting.charges(ctx, a)}


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("wards.admission.cancel", permission=ADMIT, audiences=MANAGE)
def admission_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.admission(admitting.cancel(ctx, data.id, data.reason))


@dataclass
class One:
    id: UUID


@query("wards.admission.show", permission=ADMIT, audiences=MANAGE)
def admission_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        a, rounds = admitting.show(ctx, data.id)
        return {**shapes.admission(a), "rounds": [shapes.round_(r) for r in rounds],
                "charges": admitting.charges(ctx, a)}


@query("wards.admission.charges", permission=READ, audiences=MANAGE)
def admission_charges(ctx: Context, data: One) -> dict[str, Any]:
    """The nights of a stay and their cost, as lines ready for a visit's bill (insurance.visit.bill)."""
    with refusals():
        return admitting.charges(ctx, admitting.get(ctx, data.id))


@dataclass
class OnWard:
    ward: UUID | None = None  # none: every ward


@query("wards.admission.list", permission=READ, audiences=MANAGE)
def admission_list(ctx: Context, data: OnWard) -> dict[str, Any]:
    """The board: who is in which bed now, without the clinical record."""
    with refusals():
        found = admitting.current(ctx, data.ward)
        names = admitting.names(ctx, found)
        return {"items": [shapes.board(a, names.get(a.patient_id, "")) for a in found]}


@dataclass
class OfPatient:
    patient: UUID


@query("wards.admission.of_patient", permission=ADMIT, audiences=MANAGE)
def admission_of_patient(ctx: Context, data: OfPatient) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.admission(a) for a in admitting.of_patient(ctx, data.patient)]}


@query("wards.census.show", permission=READ, audiences=MANAGE)
def census_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    return admitting.census(ctx)


OPERATIONS = [ward_set, ward_list, bed_add, bed_status, admission_admit, admission_move, admission_round,
              admission_discharge, admission_cancel, admission_show, admission_charges, admission_list,
              admission_of_patient, census_show]
