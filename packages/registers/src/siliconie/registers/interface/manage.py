"""Registers, for the people who run a place (``manage``): take or correct any register, excuse absences, and see
how a class or a student attends."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, NotFound, command, query

from ..application import taking
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "registers.read", "registers.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Take:
    class_id: UUID
    day: date | None = None  # today when left out
    subject: UUID | None = None  # a lesson's register; none for the day's
    marks: list[dict[str, Any]] = field(default_factory=list)  # [{student, status, minutes_late, note}]


@command("registers.register.take", permission=WRITE, audiences=MANAGE)
def register_take(ctx: Context, data: Take) -> dict[str, Any]:
    """Take or correct a register. Students not named are present; guardians are told of each new absence."""
    with refusals():
        return shapes.register(taking.take(ctx, vars(data), as_staff=True))


@dataclass
class One:
    id: UUID


@query("registers.register.show", permission=READ, audiences=MANAGE)
def register_show(ctx: Context, data: One) -> dict[str, Any]:
    r = store().registers.get(data.id)
    if r is None or r.container_id != ctx.container.id:
        raise NotFound(code="no_such_register")
    return shapes.register(r)


@dataclass
class ClassDays:
    class_id: UUID
    start: date | None = None  # the last 30 days when left out
    end: date | None = None
    subject: UUID | None = None


def _days(data: Any) -> tuple[date, date]:
    end = data.end or date.today()
    return data.start or end - timedelta(days=30), end


@query("registers.register.list", permission=READ, audiences=MANAGE)
def register_list(ctx: Context, data: ClassDays) -> dict[str, Any]:
    start, end = _days(data)
    found = [r for r in store().registers.of_class(data.class_id, start, end)
             if r.container_id == ctx.container.id and (data.subject is None or r.subject_id == data.subject)]
    return {"items": [shapes.brief(r) for r in found]}


@dataclass
class Excuse:
    id: UUID  # the register
    student: UUID
    note: str = ""  # why


@command("registers.mark.excuse", permission=WRITE, audiences=MANAGE)
def mark_excuse(ctx: Context, data: Excuse) -> dict[str, Any]:
    with refusals():
        taking.excuse(ctx, data.id, data.student, data.note)
        return shapes.register(store().registers.get(data.id))


@query("registers.class.summary", permission=READ, audiences=MANAGE)
def class_summary(ctx: Context, data: ClassDays) -> dict[str, Any]:
    """Each student's present, absent, late and excused counts over some days, and their attendance rate."""
    start, end = _days(data)
    with refusals():
        return {"start": start, "end": end, **taking.summary(ctx, data.class_id, start, end, data.subject)}


@dataclass
class StudentDays:
    id: UUID  # the student
    start: date | None = None
    end: date | None = None


@query("registers.student.summary", permission=READ, audiences=MANAGE)
def student_summary(ctx: Context, data: StudentDays) -> dict[str, Any]:
    s = enrolment.student(data.id)
    if s is None or s["container"] != ctx.container.id:
        raise NotFound(code="no_such_register_student")
    start, end = _days(data)
    return {"student": s["id"], "name": s["name"], "start": start, "end": end,
            **taking.of_student(s["id"], start, end)}


OPERATIONS = [register_take, register_show, register_list, mark_excuse, class_summary, student_summary]
