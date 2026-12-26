"""Maternity (``manage``): clinicians and midwives open a pregnancy, record antenatal contacts, the delivery or a
loss; the due list and figures show who to see and how the place does."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import caring
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
READ, CARE = "maternity.read", "maternity.care"
PERMISSIONS = [READ, CARE]


@dataclass
class Open:
    patient: UUID
    lmp: date | None = None  # the first day of the last period; or give edd
    edd: date | None = None  # the expected day of delivery, from a scan; worked out from lmp when left out
    gravida: int = 1
    para: int = 0
    risks: list[str] | None = None


@command("maternity.pregnancy.open", permission=CARE, audiences=MANAGE)
def pregnancy_open(ctx: Context, data: Open) -> dict[str, Any]:
    with refusals():
        return shapes.pregnancy(caring.open_pregnancy(ctx, {k: getattr(data, k) for k in (
            "patient", "lmp", "edd", "gravida", "para", "risks")}))


@dataclass
class Risks:
    id: UUID
    risks: list[str]


@command("maternity.pregnancy.risks", permission=CARE, audiences=MANAGE)
def pregnancy_risks(ctx: Context, data: Risks) -> dict[str, Any]:
    with refusals():
        return shapes.pregnancy(caring.set_risks(ctx, data.id, data.risks))


@dataclass
class ContactAdd:
    id: UUID
    weight_kg: float | None = None
    systolic: int | None = None
    diastolic: int | None = None
    fundal_height_cm: int | None = None
    fetal_heart_rate: int | None = None
    presentation: str | None = None  # cephalic, breech, transverse or unknown
    notes: str = ""
    next_due: date | None = None  # none: the next of the WHO's eight contacts


@command("maternity.contact.add", permission=CARE, audiences=MANAGE)
def contact_add(ctx: Context, data: ContactAdd) -> dict[str, Any]:
    with refusals():
        return shapes.contact(caring.add_contact(ctx, data.id, {k: getattr(data, k) for k in (
            "weight_kg", "systolic", "diastolic", "fundal_height_cm", "fetal_heart_rate", "presentation", "notes",
            "next_due")}))


@dataclass
class Deliver:
    id: UUID
    mode: str  # normal, assisted or caesarean
    babies: list[dict]  # [{"sex", "weight_g", "apgar_1", "apgar_5", "alive"}]
    at: datetime | None = None  # none: now
    where: str = "facility"  # facility, home or on_the_way
    blood_loss_ml: int | None = None
    complications: str = ""


@command("maternity.pregnancy.deliver", permission=CARE, audiences=MANAGE)
def pregnancy_deliver(ctx: Context, data: Deliver) -> dict[str, Any]:
    with refusals():
        return shapes.pregnancy(caring.deliver(ctx, data.id, {k: getattr(data, k) for k in (
            "mode", "babies", "at", "where", "blood_loss_ml", "complications")}))


@dataclass
class End:
    id: UUID
    ending: str  # miscarriage, ectopic, termination or transferred
    on: date | None = None
    note: str = ""


@command("maternity.pregnancy.end", permission=CARE, audiences=MANAGE)
def pregnancy_end(ctx: Context, data: End) -> dict[str, Any]:
    with refusals():
        return shapes.pregnancy(caring.end(ctx, data.id, data.ending, data.on, data.note))


@dataclass
class One:
    id: UUID


@query("maternity.pregnancy.show", permission=CARE, audiences=MANAGE)
def pregnancy_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        x, contacts = caring.show(ctx, data.id)
        return {**shapes.pregnancy(x), "contacts": [shapes.contact(c) for c in contacts]}


@dataclass
class OfPatient:
    patient: UUID


@query("maternity.pregnancy.of_patient", permission=CARE, audiences=MANAGE)
def pregnancy_of_patient(ctx: Context, data: OfPatient) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.pregnancy(x) for x in caring.of_patient(ctx, data.patient)]}


@dataclass
class Due:
    within: int = 7  # days ahead


@query("maternity.due.list", permission=READ, audiences=MANAGE)
def due_list(ctx: Context, data: Due) -> dict[str, Any]:
    """Mothers whose next contact is due within the days given, or overdue, with any warning signs last time."""
    found = caring.due(ctx, max(0, min(int(data.within), 60)))
    names = caring.names(ctx, [x for x, _, _ in found])
    return {"items": [shapes.due(x, when, flags, names.get(x.patient_id, "")) for x, when, flags in found]}


@dataclass
class Period:
    first: date | None = None
    last: date | None = None


@query("maternity.figures.show", permission=READ, audiences=MANAGE)
def figures_show(ctx: Context, data: Period) -> dict[str, Any]:
    with refusals():
        return caring.figures(ctx, data.first, data.last)


OPERATIONS = [pregnancy_open, pregnancy_risks, contact_add, pregnancy_deliver, pregnancy_end, pregnancy_show,
              pregnancy_of_patient, due_list, figures_show]
