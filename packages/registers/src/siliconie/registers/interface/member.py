"""Registers for teachers, students and guardians (``member``): a teacher takes their classes' registers; a student
or guardian sees how they attend."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, NotFound, command, query

from ..application import taking
from ..application.ports import refusals
from . import shapes

MEMBER = ["member"]
OWN = "registers.mine"
PERMISSIONS = [OWN]


@dataclass
class Take:
    class_id: UUID
    day: date | None = None
    subject: UUID | None = None  # the lesson's subject; none for the day's register (the class teacher's)
    marks: list[dict[str, Any]] = field(default_factory=list)


@command("registers.take", permission=OWN, audiences=MEMBER)
def take(ctx: Context, data: Take) -> dict[str, Any]:
    """A teacher takes the register of a class they lead (the day's) or teach (that lesson's), and may correct it for
    a few days."""
    with refusals():
        return shapes.register(taking.take(ctx, vars(data), as_staff=False))


@dataclass
class StudentDays:
    id: UUID  # the student
    start: date | None = None
    end: date | None = None


@query("registers.mine.summary", permission=OWN, audiences=MEMBER)
def mine_summary(ctx: Context, data: StudentDays) -> dict[str, Any]:
    """How a student attends: oneself, or one's child."""
    if data.id not in enrolment.mine(ctx.actor.id, ctx.container.id):
        raise NotFound(code="no_such_register_student")
    end = data.end or date.today()
    start = data.start or end - timedelta(days=30)
    return {"student": data.id, "start": start, "end": end, **taking.of_student(data.id, start, end)}


OPERATIONS = [take, mine_summary]
