"""Students, their guardians, enrolments and classes, for the people who run a place (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import enrolling, students
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "enrolment.read", "enrolment.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class Filter(Page):
    q: str = ""  # name, number, phone or email
    active: bool | None = None
    class_id: UUID | None = None  # only those sitting in this class


@query("enrolment.student.list", permission=READ, audiences=MANAGE)
def student_list(ctx: Context, data: Filter) -> dict[str, Any]:
    ids = None
    if data.class_id is not None:
        ids = [p.student_id for p in store().placements.in_class(data.class_id)]
    out = page_of(ctx, lambda after, limit: store().students.page(
        ctx.container.id, after, limit, words=data.q[:100], active=data.active, ids=ids), data, lambda s: s)
    return {**out, "items": [shapes.row(s) for s in out["items"]]}


@query("enrolment.student.show", permission=READ, audiences=MANAGE)
def student_show(ctx: Context, data: One) -> dict[str, Any]:
    """A student with their guardians, enrolments and classes."""
    with refusals():
        return shapes.full(students.student(ctx, data.id))


@dataclass
class Details:
    name: str | None = None
    number: str | None = None  # left out: the next S00001
    date_of_birth: date | None = None
    sex: str | None = None
    email: str | None = None
    phone: str | None = None
    notes: str | None = None
    person: UUID | None = None  # their own account


@command("enrolment.student.create", permission=WRITE, audiences=MANAGE)
def student_create(ctx: Context, data: Details) -> dict[str, Any]:
    with refusals():
        return shapes.full(students.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class Update(Details):
    id: UUID
    clear: list[str] = field(default_factory=list)  # person, date_of_birth: set to none


@command("enrolment.student.update", permission=WRITE, audiences=MANAGE)
def student_update(ctx: Context, data: Update) -> dict[str, Any]:
    with refusals():
        given = given_of(data, ("id", "clear"))
        for f in data.clear:
            if f in ("person", "date_of_birth"):
                given[f] = None
        return shapes.full(students.change(ctx, data.id, given))


@dataclass
class GuardianDetails:
    name: str | None = None
    relation: str | None = None
    phone: str | None = None
    email: str | None = None
    person: UUID | None = None  # their account: they see the student's classes
    primary: bool | None = None


@dataclass(kw_only=True)
class GuardianAdd(GuardianDetails):
    id: UUID  # the student


@command("enrolment.guardian.add", permission=WRITE, audiences=MANAGE)
def guardian_add(ctx: Context, data: GuardianAdd) -> dict[str, Any]:
    with refusals():
        g = students.add_guardian(ctx, data.id, given_of(data))
        return shapes.full(store().students.get(g.student_id))


@dataclass(kw_only=True)
class GuardianUpdate(GuardianDetails):
    id: UUID  # the guardian


@command("enrolment.guardian.update", permission=WRITE, audiences=MANAGE)
def guardian_update(ctx: Context, data: GuardianUpdate) -> dict[str, Any]:
    with refusals():
        g = students.change_guardian(ctx, data.id, given_of(data))
        return shapes.full(store().students.get(g.student_id))


@command("enrolment.guardian.remove", permission=WRITE, audiences=MANAGE)
def guardian_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        students.remove_guardian(ctx, data.id)
    return {"removed": True}


@dataclass
class Enrol:
    id: UUID  # the student
    programme: UUID
    period: UUID  # the year or term it starts in
    stage: int = 1
    class_id: UUID | None = None  # and sit them in this class straight away


@command("enrolment.enrol", permission=WRITE, audiences=MANAGE)
def enrol(ctx: Context, data: Enrol) -> dict[str, Any]:
    with refusals():
        enrolling.enrol(ctx, data.id, given_of(data, ("id", "class_id")))
        if data.class_id is not None:
            enrolling.place(ctx, data.id, data.class_id)
        return shapes.full(store().students.get(data.id))


@dataclass
class Move:
    id: UUID  # the enrolment
    action: str  # suspend, resume, withdraw, graduate, transfer
    reason: str = ""


@command("enrolment.enrolment.move", permission=WRITE, audiences=MANAGE)
def enrolment_move(ctx: Context, data: Move) -> dict[str, Any]:
    """Suspend, resume, withdraw, graduate or transfer. One that ends leaves its classes; a student with nothing
    left is no longer active."""
    with refusals():
        x = enrolling.move(ctx, data.id, data.action, data.reason)
        return shapes.full(store().students.get(x.student_id))


@dataclass
class Place:
    id: UUID  # the student
    class_id: UUID


@command("enrolment.place", permission=WRITE, audiences=MANAGE)
def place(ctx: Context, data: Place) -> dict[str, Any]:
    """Sit a student in a class of their programme and stage; for the same year or term, that moves them."""
    with refusals():
        enrolling.place(ctx, data.id, data.class_id)
        return shapes.full(store().students.get(data.id))


@command("enrolment.unplace", permission=WRITE, audiences=MANAGE)
def unplace(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        enrolling.unplace(ctx, data.id)
    return {"removed": True}


@dataclass
class Promote:
    from_class: UUID
    to_class: UUID | None = None  # a class of the next stage; none from the last stage: they graduate
    leave: list[UUID] = field(default_factory=list)  # students who stay, to repeat


@command("enrolment.promote", permission=WRITE, audiences=MANAGE)
def promote(ctx: Context, data: Promote) -> dict[str, Any]:
    """Move a whole class up a stage into a class of next year, or graduate it from the last stage."""
    with refusals():
        return enrolling.promote(ctx, data.from_class, data.to_class, leave=data.leave)


@query("enrolment.class.roster", permission=READ, audiences=MANAGE)
def class_roster(ctx: Context, data: One) -> dict[str, Any]:
    """Who sits in a class."""
    seats = store().placements.in_class(data.id)
    found = {s.id: s for s in store().students.many({p.student_id for p in seats})}
    return {"items": sorted((shapes.student(found[p.student_id]) for p in seats if p.student_id in found
                             and found[p.student_id].container_id == ctx.container.id),
                            key=lambda r: r["name"].casefold())}


OPERATIONS = [student_list, student_show, student_create, student_update, guardian_add, guardian_update,
              guardian_remove, enrol, enrolment_move, place, unplace, promote, class_roster]
