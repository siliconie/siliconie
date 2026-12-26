"""Immunisations (``manage``): the place's vaccine schedule, putting patients on it, giving and voiding doses,
each patient's card, who is due, and figures."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import giving
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, GIVE, SETUP = "immunisations.read", "immunisations.give", "immunisations.setup"
PERMISSIONS = [READ, GIVE, SETUP]


@dataclass
class VaccineSet:
    id: UUID | None = None  # none: a new vaccine
    code: str | None = None  # BCG, OPV, PENTA...
    name: str | None = None
    weeks: list[int] | None = None  # each dose's age in weeks, 0 at birth: [6, 10, 14]
    active: bool | None = None


@command("immunisations.vaccine.set", permission=SETUP, audiences=MANAGE)
def vaccine_set(ctx: Context, data: VaccineSet) -> dict[str, Any]:
    given = {k: getattr(data, k) for k in ("code", "name", "weeks", "active") if getattr(data, k) is not None}
    with refusals():
        return shapes.vaccine(giving.set_vaccine(ctx, data.id, given))


@dataclass
class Nothing:
    pass


@query("immunisations.vaccine.list", permission=READ, audiences=MANAGE)
def vaccine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.vaccine(v) for v in store().vaccines.of(ctx.container.id)]}


@dataclass
class Patient:
    patient: UUID


@command("immunisations.patient.enrol", permission=GIVE, audiences=MANAGE)
def patient_enrol(ctx: Context, data: Patient) -> dict[str, Any]:
    """Put a patient on the schedule: their doses are followed and whoever their record is linked to is reminded."""
    with refusals():
        giving.enrol(ctx, data.patient)
        return shapes.card(*giving.card(ctx, data.patient))


@dataclass
class Give:
    patient: UUID
    vaccine: UUID
    given_on: date | None = None  # none: today
    batch: str = ""
    site: str = "other"  # left_arm, right_arm, left_thigh, right_thigh, oral or other
    notes: str = ""


@command("immunisations.dose.give", permission=GIVE, audiences=MANAGE)
def dose_give(ctx: Context, data: Give) -> dict[str, Any]:
    with refusals():
        return shapes.dose(giving.give(ctx, {k: getattr(data, k) for k in (
            "patient", "vaccine", "given_on", "batch", "site", "notes")}))


@dataclass
class Void:
    id: UUID
    reason: str


@command("immunisations.dose.void", permission=GIVE, audiences=MANAGE)
def dose_void(ctx: Context, data: Void) -> dict[str, Any]:
    with refusals():
        return shapes.dose(giving.void(ctx, data.id, data.reason))


@query("immunisations.card.show", permission=READ, audiences=MANAGE)
def card_show(ctx: Context, data: Patient) -> dict[str, Any]:
    with refusals():
        return shapes.card(*giving.card(ctx, data.patient))


@dataclass
class Due:
    within: int = 7  # days ahead


@query("immunisations.due.list", permission=READ, audiences=MANAGE)
def due_list(ctx: Context, data: Due) -> dict[str, Any]:
    return {"items": giving.due(ctx, max(0, min(int(data.within), 90)))}


@dataclass
class Period:
    first: date | None = None
    last: date | None = None


@query("immunisations.figures.show", permission=READ, audiences=MANAGE)
def figures_show(ctx: Context, data: Period) -> dict[str, Any]:
    with refusals():
        return giving.figures(ctx, data.first, data.last)


OPERATIONS = [vaccine_set, vaccine_list, patient_enrol, dose_give, dose_void, card_show, due_list, figures_show]
