"""The gradebook for teachers, students and guardians (``member``): a subject's teacher sets and marks their
class's assessments; a student or guardian sees published marks and the report card."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, NotFound, command, query

from ..application import marking, results
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
OWN = "gradebook.mine"
PERMISSIONS = [OWN]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class Listing:
    class_id: UUID
    subject: UUID


@query("gradebook.teach.list", permission=OWN, audiences=MEMBER)
def teach_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The assessments of a class and subject one teaches."""
    with refusals():
        marking.may_mark(ctx, data.class_id, data.subject, as_staff=False)
    return {"items": [shapes.assessment(a) for a in store().assessments.of_class(data.class_id,
                                                                                 subject=data.subject)]}


@dataclass(kw_only=True)
class Create:
    class_id: UUID
    subject: UUID
    name: str
    kind: str | None = None
    out_of: Decimal | None = None
    weight: Decimal | None = None
    held_on: date | None = None


@command("gradebook.teach.create", permission=OWN, audiences=MEMBER)
def teach_create(ctx: Context, data: Create) -> dict[str, Any]:
    with refusals():
        return shapes.assessment(marking.create(ctx, given_of(data), as_staff=False))


@dataclass
class One:
    id: UUID


@query("gradebook.teach.show", permission=OWN, audiences=MEMBER)
def teach_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.assessment(marking.assessment(ctx, data.id, as_staff=False), with_marks=True)


@dataclass
class Mark:
    id: UUID
    marks: list[dict[str, Any]] = field(default_factory=list)


@command("gradebook.teach.mark", permission=OWN, audiences=MEMBER)
def teach_mark(ctx: Context, data: Mark) -> dict[str, Any]:
    """Set marks until the assessment is published; after that, ask the office."""
    with refusals():
        return shapes.assessment(marking.mark(ctx, data.id, data.marks, as_staff=False), with_marks=True)


@command("gradebook.teach.publish", permission=OWN, audiences=MEMBER)
def teach_publish(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.assessment(marking.publish(ctx, data.id, as_staff=False))


@dataclass
class Card:
    student: UUID
    class_id: UUID
    period: UUID | None = None


@query("gradebook.mine.report_card", permission=OWN, audiences=MEMBER)
def mine_card(ctx: Context, data: Card) -> dict[str, Any]:
    """One's own report card, or one's child's, from published marks."""
    if data.student not in enrolment.mine(ctx.actor.id, ctx.container.id):
        raise NotFound(code="no_such_gradebook_student")
    found = results.report_card(ctx.container.id, data.class_id, data.student, period=data.period,
                                published_only=True)
    if found is None:
        raise NotFound(code="no_such_gradebook_student")
    return found


OPERATIONS = [teach_list, teach_create, teach_show, teach_mark, teach_publish, mine_card]
