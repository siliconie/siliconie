"""The gradebook, for the people who run a place (``manage``): grading scales, any class's assessments and marks,
and results."""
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

MANAGE = ["manage"]
READ, WRITE = "gradebook.read", "gradebook.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class Nothing:
    pass


@query("gradebook.scale.list", permission=READ, audiences=MANAGE)
def scale_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.scale(s) for s in store().scales.of(ctx.container.id)]}


@dataclass
class ScaleSet:
    id: UUID | None = None  # none: a new scale
    name: str | None = None
    bands: list[dict[str, Any]] | None = None  # from the top: [{from: 75, grade: "A", points: 1, remark}]
    default: bool | None = None


@command("gradebook.scale.set", permission=WRITE, audiences=MANAGE)
def scale_set(ctx: Context, data: ScaleSet) -> dict[str, Any]:
    """Make or change a grading scale. The first is the default; another can be made the default."""
    with refusals():
        return shapes.scale(marking.set_scale(ctx, data.id, given_of(data)))


@command("gradebook.scale.remove", permission=WRITE, audiences=MANAGE)
def scale_remove(ctx: Context, data: One) -> dict[str, Any]:
    s = store().scales.get(data.id)
    if s is None or s.container_id != ctx.container.id:
        raise NotFound(code="no_such_scale")
    store().scales.remove(s.id)
    return {"removed": True}


@dataclass
class Listing:
    class_id: UUID
    subject: UUID | None = None
    period: UUID | None = None


@query("gradebook.assessment.list", permission=READ, audiences=MANAGE)
def assessment_list(ctx: Context, data: Listing) -> dict[str, Any]:
    found = [a for a in store().assessments.of_class(data.class_id, subject=data.subject, period=data.period)
             if a.container_id == ctx.container.id]
    return {"items": [shapes.assessment(a) for a in found]}


@query("gradebook.assessment.show", permission=READ, audiences=MANAGE)
def assessment_show(ctx: Context, data: One) -> dict[str, Any]:
    """An assessment with every student's marks."""
    with refusals():
        return shapes.assessment(marking.assessment(ctx, data.id), with_marks=True)


@dataclass
class Details:
    name: str | None = None
    kind: str | None = None  # test, exam, assignment, project, practical, other
    out_of: Decimal | None = None
    weight: Decimal | None = None
    held_on: date | None = None
    period: UUID | None = None  # the term it counts in; the class's year or term when left out


@dataclass(kw_only=True)
class Create(Details):
    class_id: UUID
    subject: UUID


@command("gradebook.assessment.create", permission=WRITE, audiences=MANAGE)
def assessment_create(ctx: Context, data: Create) -> dict[str, Any]:
    with refusals():
        return shapes.assessment(marking.create(ctx, given_of(data), as_staff=True))


@dataclass(kw_only=True)
class Update(Details):
    id: UUID


@command("gradebook.assessment.update", permission=WRITE, audiences=MANAGE)
def assessment_update(ctx: Context, data: Update) -> dict[str, Any]:
    with refusals():
        return shapes.assessment(marking.change(ctx, data.id, given_of(data), as_staff=True))


@command("gradebook.assessment.remove", permission=WRITE, audiences=MANAGE)
def assessment_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        marking.remove(ctx, data.id, as_staff=True)
    return {"removed": True}


@dataclass
class Mark:
    id: UUID
    marks: list[dict[str, Any]] = field(default_factory=list)  # [{student, marks, absent, comment}]


@command("gradebook.assessment.mark", permission=WRITE, audiences=MANAGE)
def assessment_mark(ctx: Context, data: Mark) -> dict[str, Any]:
    with refusals():
        return shapes.assessment(marking.mark(ctx, data.id, data.marks, as_staff=True), with_marks=True)


@dataclass
class Publish:
    id: UUID
    undo: bool = False  # take it back to draft


@command("gradebook.assessment.publish", permission=WRITE, audiences=MANAGE)
def assessment_publish(ctx: Context, data: Publish) -> dict[str, Any]:
    """Let students and guardians see the marks, and tell them; or take it back."""
    with refusals():
        return shapes.assessment(marking.publish(ctx, data.id, as_staff=True, undo=data.undo))


@dataclass
class Results:
    class_id: UUID
    period: UUID | None = None  # one term's assessments; all when left out


@query("gradebook.class.results", permission=READ, audiences=MANAGE)
def class_results(ctx: Context, data: Results) -> dict[str, Any]:
    """Every student's percentage and grade in each subject, their average and place, and each subject's mean."""
    with refusals():
        marking._class(ctx, data.class_id)
    return results.class_results(ctx.container.id, data.class_id, period=data.period)


@dataclass
class Card:
    class_id: UUID
    student: UUID
    period: UUID | None = None


@query("gradebook.report_card", permission=READ, audiences=MANAGE)
def report_card(ctx: Context, data: Card) -> dict[str, Any]:
    with refusals():
        marking._class(ctx, data.class_id)
    found = results.report_card(ctx.container.id, data.class_id, data.student, period=data.period)
    if found is None:
        raise NotFound(code="no_such_gradebook_student")
    s = enrolment.student(data.student)
    return {**found, "number": s["number"] if s else ""}


OPERATIONS = [scale_list, scale_set, scale_remove, assessment_list, assessment_show, assessment_create,
              assessment_update, assessment_remove, assessment_mark, assessment_publish, class_results, report_card]
