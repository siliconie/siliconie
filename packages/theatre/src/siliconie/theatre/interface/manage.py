"""Theatre (``manage``): the place keeps its theatres; clinicians book operations on their lists; the team goes
through the safety checklist, and the surgeon writes the operation record."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import operating
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, BOOK, WORK, SETUP = "theatre.read", "theatre.book", "theatre.work", "theatre.setup"
PERMISSIONS = [READ, BOOK, WORK, SETUP]


@dataclass
class RoomSet:
    id: UUID | None = None  # none: a new theatre
    name: str | None = None
    active: bool | None = None


@command("theatre.room.set", permission=SETUP, audiences=MANAGE)
def room_set(ctx: Context, data: RoomSet) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in ("name", "active") if getattr(data, k) is not None}
        return shapes.room(operating.set_room(ctx, data.id, given))


@dataclass
class Nothing:
    pass


@query("theatre.room.list", permission=READ, audiences=MANAGE)
def room_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.room(r) for r in store().rooms.of(ctx.container.id)],
            "checklist": shapes.checklist()}


@dataclass
class Book:
    visit: UUID
    theatre: UUID
    procedure: str
    scheduled_at: datetime
    minutes: int = 60
    urgency: str = "elective"  # elective, urgent or emergency; an emergency may go on a list that is full
    code: str = ""
    surgeon: UUID | None = None  # none: whoever books
    anaesthetist: UUID | None = None


@command("theatre.operation.book", permission=BOOK, audiences=MANAGE)
def operation_book(ctx: Context, data: Book) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.book(ctx, {k: getattr(data, k) for k in (
            "visit", "theatre", "procedure", "scheduled_at", "minutes", "urgency", "code", "surgeon",
            "anaesthetist")}))


@dataclass
class Reschedule:
    id: UUID
    theatre: UUID | None = None
    scheduled_at: datetime | None = None
    minutes: int | None = None


@command("theatre.operation.reschedule", permission=BOOK, audiences=MANAGE)
def operation_reschedule(ctx: Context, data: Reschedule) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.reschedule(ctx, data.id, {
            "theatre": data.theatre, "scheduled_at": data.scheduled_at, "minutes": data.minutes}))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("theatre.operation.cancel", permission=BOOK, audiences=MANAGE)
def operation_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.cancel(ctx, data.id, data.reason))


@dataclass
class Check:
    id: UUID
    answers: dict[str, str]  # every item of the phase: yes, or na where it may not apply


@command("theatre.operation.sign_in", permission=WORK, audiences=MANAGE)
def operation_sign_in(ctx: Context, data: Check) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.sign_in(ctx, data.id, data.answers))


@command("theatre.operation.time_out", permission=WORK, audiences=MANAGE)
def operation_time_out(ctx: Context, data: Check) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.time_out(ctx, data.id, data.answers))


@dataclass
class Finish:
    id: UUID
    answers: dict[str, str]  # the sign-out checks
    anaesthesia: str  # general, spinal, epidural, regional, local or sedation
    performed: str
    findings: str
    complications: str = ""
    blood_loss_ml: int | None = None
    specimens: str = ""
    implants: str = ""


@command("theatre.operation.finish", permission=WORK, audiences=MANAGE)
def operation_finish(ctx: Context, data: Finish) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.finish(ctx, data.id, data.answers, {k: getattr(data, k) for k in (
            "anaesthesia", "performed", "findings", "complications", "blood_loss_ml", "specimens", "implants")}))


@dataclass
class Addendum:
    id: UUID
    note: str


@command("theatre.operation.addendum", permission=WORK, audiences=MANAGE)
def operation_addendum(ctx: Context, data: Addendum) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.addendum(ctx, data.id, data.note))


@dataclass
class One:
    id: UUID


@query("theatre.operation.show", permission=WORK, audiences=MANAGE)
def operation_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.operation(operating.show(ctx, data.id))


@dataclass
class Day:
    day: date | None = None  # none: today where the place is
    theatre: UUID | None = None  # none: every theatre


@query("theatre.list.show", permission=READ, audiences=MANAGE)
def list_show(ctx: Context, data: Day) -> dict[str, Any]:
    with refusals():
        found = operating.day_list(ctx, data.day, data.theatre)
        names = operating.names(ctx, found)
        return {"items": [shapes.listed(o, names.get(o.patient_id, "")) for o in found]}


@dataclass
class OfPatient:
    patient: UUID


@query("theatre.operation.of_patient", permission=WORK, audiences=MANAGE)
def operation_of_patient(ctx: Context, data: OfPatient) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.operation(o) for o in operating.of_patient(ctx, data.patient)]}


@dataclass
class Period:
    first: date | None = None  # none: 30 days before last
    last: date | None = None  # none: today


@query("theatre.figures.show", permission=READ, audiences=MANAGE)
def figures_show(ctx: Context, data: Period) -> dict[str, Any]:
    with refusals():
        return operating.figures(ctx, data.first, data.last)


OPERATIONS = [room_set, room_list, operation_book, operation_reschedule, operation_cancel, operation_sign_in,
              operation_time_out, operation_finish, operation_addendum, operation_show, list_show,
              operation_of_patient, figures_show]
