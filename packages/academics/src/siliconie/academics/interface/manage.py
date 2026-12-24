"""A place's academic shape, for the people who run it (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import classes, periods, programmes
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "academics.read", "academics.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


# -- years and terms --------------------------------------------------------------------------------------------

@dataclass
class Periods:
    year: UUID | None = None  # only this year's terms


@query("academics.period.list", permission=READ, audiences=MANAGE)
def period_list(ctx: Context, data: Periods) -> dict[str, Any]:
    """Years, each with its terms; or one year's terms."""
    found = store().periods.of(ctx.container.id)
    if data.year is not None:
        return {"items": [shapes.period(p) for p in found if p.parent_id == data.year]}
    return {"items": [{**shapes.period(y), "terms": [shapes.period(t) for t in found if t.parent_id == y.id]}
                      for y in found if y.kind == e.YEAR]}


@dataclass
class PeriodDetails:
    name: str | None = None
    start_on: date | None = None
    end_on: date | None = None


@dataclass(kw_only=True)
class PeriodCreate(PeriodDetails):
    kind: str = "year"  # year or term
    year: UUID | None = None  # a term's year


@command("academics.period.create", permission=WRITE, audiences=MANAGE)
def period_create(ctx: Context, data: PeriodCreate) -> dict[str, Any]:
    with refusals():
        return shapes.period(periods.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class PeriodUpdate(PeriodDetails):
    id: UUID


@command("academics.period.update", permission=WRITE, audiences=MANAGE)
def period_update(ctx: Context, data: PeriodUpdate) -> dict[str, Any]:
    with refusals():
        return shapes.period(periods.change(ctx, data.id, given_of(data)))


@command("academics.period.open", permission=WRITE, audiences=MANAGE)
def period_open(ctx: Context, data: One) -> dict[str, Any]:
    """Open a year, or a term of an open year; or reopen a closed one."""
    with refusals():
        return shapes.period(periods.move(ctx, data.id, e.OPEN))


@command("academics.period.close", permission=WRITE, audiences=MANAGE)
def period_close(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.period(periods.move(ctx, data.id, e.CLOSED))


@command("academics.period.remove", permission=WRITE, audiences=MANAGE)
def period_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Only a planned year or term with nothing in it goes."""
    with refusals():
        periods.remove(ctx, data.id)
    return {"removed": True}


# -- programmes and their curriculum ----------------------------------------------------------------------------

@dataclass
class Listing:
    active_only: bool = False


@query("academics.programme.list", permission=READ, audiences=MANAGE)
def programme_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.programme(p) for p in store().programmes.of(ctx.container.id,
                                                                          active_only=data.active_only)]}


@query("academics.programme.show", permission=READ, audiences=MANAGE)
def programme_show(ctx: Context, data: One) -> dict[str, Any]:
    """A programme with its curriculum, stage by stage."""
    with refusals():
        return shapes.curriculum(programmes.programme(ctx, data.id))


@dataclass
class ProgrammeDetails:
    code: str | None = None
    name: str | None = None
    description: str | None = None
    level: str | None = None
    stages: int | None = None
    stage_label: str | None = None  # Form, Standard, Year, Level
    active: bool | None = None


@command("academics.programme.create", permission=WRITE, audiences=MANAGE)
def programme_create(ctx: Context, data: ProgrammeDetails) -> dict[str, Any]:
    with refusals():
        return shapes.programme(programmes.create_programme(ctx, given_of(data)))


@dataclass(kw_only=True)
class ProgrammeUpdate(ProgrammeDetails):
    id: UUID


@command("academics.programme.update", permission=WRITE, audiences=MANAGE)
def programme_update(ctx: Context, data: ProgrammeUpdate) -> dict[str, Any]:
    with refusals():
        return shapes.programme(programmes.change_programme(ctx, data.id, given_of(data)))


@command("academics.programme.remove", permission=WRITE, audiences=MANAGE)
def programme_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        programmes.remove_programme(ctx, data.id)
    return {"removed": True}


@dataclass
class EntrySet:
    programme: UUID
    stage: int
    subject: UUID
    required: bool | None = None
    credits: Decimal | None = None
    prerequisites: list[UUID] | None = None


@command("academics.curriculum.set", permission=WRITE, audiences=MANAGE)
def curriculum_set(ctx: Context, data: EntrySet) -> dict[str, Any]:
    """Put a subject in a stage of a programme, or change how it is taken there."""
    with refusals():
        programmes.set_entry(ctx, data.programme, given_of(data, ("programme",)))
        return shapes.curriculum(programmes.programme(ctx, data.programme))


@command("academics.curriculum.remove", permission=WRITE, audiences=MANAGE)
def curriculum_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Take a subject out of a stage. Classes already made keep it until it is dropped from them."""
    with refusals():
        programmes.remove_entry(ctx, data.id)
    return {"removed": True}


# -- subjects ---------------------------------------------------------------------------------------------------

@query("academics.subject.list", permission=READ, audiences=MANAGE)
def subject_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.subject(s) for s in store().subjects.of(ctx.container.id,
                                                                      active_only=data.active_only)]}


@dataclass
class SubjectDetails:
    code: str | None = None
    name: str | None = None
    description: str | None = None
    active: bool | None = None


@command("academics.subject.create", permission=WRITE, audiences=MANAGE)
def subject_create(ctx: Context, data: SubjectDetails) -> dict[str, Any]:
    with refusals():
        return shapes.subject(programmes.create_subject(ctx, given_of(data)))


@dataclass(kw_only=True)
class SubjectUpdate(SubjectDetails):
    id: UUID


@command("academics.subject.update", permission=WRITE, audiences=MANAGE)
def subject_update(ctx: Context, data: SubjectUpdate) -> dict[str, Any]:
    with refusals():
        return shapes.subject(programmes.change_subject(ctx, data.id, given_of(data)))


@command("academics.subject.remove", permission=WRITE, audiences=MANAGE)
def subject_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Only a subject nothing uses goes; make one in use inactive instead."""
    with refusals():
        programmes.remove_subject(ctx, data.id)
    return {"removed": True}


# -- classes and who teaches what -------------------------------------------------------------------------------

@dataclass
class ClassFilter:
    period: UUID | None = None
    programme: UUID | None = None
    stage: int | None = None


@query("academics.class.list", permission=READ, audiences=MANAGE)
def class_list(ctx: Context, data: ClassFilter) -> dict[str, Any]:
    return {"items": shapes.classes(store().classes.of(ctx.container.id, period=data.period,
                                                       programme=data.programme, stage=data.stage))}


@query("academics.class.show", permission=READ, audiences=MANAGE)
def class_show(ctx: Context, data: One) -> dict[str, Any]:
    """A class with its subjects and their teachers."""
    with refusals():
        return shapes.full_class(classes.class_group(ctx, data.id))


@dataclass
class ClassDetails:
    label: str | None = None  # A, Blue, Morning
    name: str | None = None  # left out: made from the stage and label (Form 1 A)
    teacher: UUID | None = None  # the class teacher
    capacity: int | None = None
    room: str | None = None


@dataclass(kw_only=True)
class ClassCreate(ClassDetails):
    period: UUID  # the year or term
    programme: UUID
    stage: int


@command("academics.class.create", permission=WRITE, audiences=MANAGE)
def class_create(ctx: Context, data: ClassCreate) -> dict[str, Any]:
    """Make a class; it takes every subject its stage's curriculum lists, with no teacher yet."""
    with refusals():
        return shapes.full_class(classes.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class ClassUpdate(ClassDetails):
    id: UUID
    active: bool | None = None
    clear: list[str] = field(default_factory=list)  # teacher, capacity: set to none


@command("academics.class.update", permission=WRITE, audiences=MANAGE)
def class_update(ctx: Context, data: ClassUpdate) -> dict[str, Any]:
    with refusals():
        given = given_of(data, ("id", "clear"))
        for f in data.clear:
            if f in ("teacher", "capacity"):
                given[f] = None
        return shapes.full_class(classes.change(ctx, data.id, given))


@command("academics.class.remove", permission=WRITE, audiences=MANAGE)
def class_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        classes.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class TeachingAdd:
    id: UUID  # the class
    subject: UUID
    teacher: UUID | None = None
    hours: Decimal | None = None


@command("academics.teaching.add", permission=WRITE, audiences=MANAGE)
def teaching_add(ctx: Context, data: TeachingAdd) -> dict[str, Any]:
    """Give a class another subject: one its curriculum offers, or any where the place does not keep to it."""
    with refusals():
        t = classes.add_subject(ctx, data.id, given_of(data))
        return shapes.full_class(store().classes.get(t.class_id))


@dataclass
class TeachingAssign:
    id: UUID  # the class's subject
    teacher: UUID | None = None
    hours: Decimal | None = None
    clear: bool = False  # no teacher for now


@command("academics.teaching.assign", permission=WRITE, audiences=MANAGE)
def teaching_assign(ctx: Context, data: TeachingAssign) -> dict[str, Any]:
    """Say who teaches a class's subject, and for how many hours a week."""
    with refusals():
        given = given_of(data, ("id", "clear"))
        if data.clear:
            given["teacher"] = None
        t = classes.assign(ctx, data.id, given)
        return shapes.full_class(store().classes.get(t.class_id))


@command("academics.teaching.remove", permission=WRITE, audiences=MANAGE)
def teaching_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        classes.drop_subject(ctx, data.id)
    return {"removed": True}


OPERATIONS = [period_list, period_create, period_update, period_open, period_close, period_remove, programme_list,
              programme_show, programme_create, programme_update, programme_remove, curriculum_set,
              curriculum_remove, subject_list, subject_create, subject_update, subject_remove, class_list,
              class_show, class_create, class_update, class_remove, teaching_add, teaching_assign, teaching_remove]
