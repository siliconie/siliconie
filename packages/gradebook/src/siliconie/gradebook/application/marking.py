"""Scales, assessments and marks. A subject's teacher sets and marks their class's assessments; the office may do
any. Marks are seen by students and guardians once the assessment is published."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.academics.interface import api as academics
from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Published
from .ports import as_uuid, now, store

HUNDRED = rules.HUNDRED


def scale_of(place: UUID) -> list[dict[str, str]]:
    found = store().scales.of(place)
    chosen = next((s for s in found if s.default), found[0] if found else None)
    return chosen.bands if chosen else []


def set_scale(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Scale:
    if key is None:
        s = e.Scale(id=new_id(), container_id=ctx.container.id, name="", default=not store().scales.of(
            ctx.container.id))
        s.name = rules.text(given.get("name"), "name", 60, needed=True)
        s.bands = rules.bands(given.get("bands"))
        store().scales.add(s)
    else:
        s = store().scales.get(key)
        if s is None or s.container_id != ctx.container.id:
            raise Refused("no_such_scale")
        if "name" in given:
            s.name = rules.text(given["name"], "name", 60, needed=True)
        if "bands" in given:
            s.bands = rules.bands(given["bands"])
    if given.get("default"):
        for o in store().scales.of(ctx.container.id):
            if o.id != s.id and o.default:
                o.default = False
                store().scales.save(o)
        s.default = True
    store().scales.save(s)
    return s


def _class(ctx: Context, class_id: UUID) -> dict[str, Any]:
    c = academics.class_of(class_id)
    if c is None or c["container"] != ctx.container.id:
        raise Rejected("class_id", "no_such_gradebook_class")
    return c


def may_mark(ctx: Context, class_id: UUID, subject: UUID, *, as_staff: bool) -> None:
    if not as_staff and not academics.teaches(ctx.actor.id, class_id, subject):
        raise Refused("not_your_subject")


def assessment(ctx: Context, key: UUID, *, as_staff: bool = True) -> e.Assessment:
    a = store().assessments.get(key)
    if a is None or a.container_id != ctx.container.id:
        raise Refused("no_such_assessment")
    may_mark(ctx, a.class_id, a.subject_id, as_staff=as_staff)
    return a


def _details(a: e.Assessment, given: dict[str, Any]) -> None:
    if "name" in given:
        a.name = rules.text(given["name"], "name", 80, needed=True)
    if "kind" in given:
        if given["kind"] not in e.KINDS:
            raise Rejected("kind", "invalid_assessment_kind")
        a.kind = given["kind"]
    if "out_of" in given:
        out_of = rules.amount(given["out_of"], "out_of", rules.HUNDRED / 100, rules.HUNDRED * 10)
        if any(s.marks is not None and s.marks > out_of for s in store().scores.of(a.id)):
            raise Rejected("out_of", "marks_above_out_of")
        a.out_of = out_of
    if "weight" in given:
        a.weight = rules.amount(given["weight"], "weight", rules.HUNDRED / 1000, rules.HUNDRED)
    if "held_on" in given:
        a.held_on = given["held_on"] if isinstance(given["held_on"], date) else None
    if "period" in given:
        a.period_id = as_uuid(given["period"], "period")


def create(ctx: Context, given: dict[str, Any], *, as_staff: bool) -> e.Assessment:
    c = _class(ctx, as_uuid(given.get("class_id"), "class_id") or _missing("class_id"))
    subject = as_uuid(given.get("subject"), "subject") or _missing("subject")
    if not any(s["subject"] == subject for s in academics.subjects_of(c["id"])):
        raise Rejected("subject", "class_does_not_take_subject")
    may_mark(ctx, c["id"], subject, as_staff=as_staff)
    a = e.Assessment(id=new_id(), container_id=ctx.container.id, class_id=c["id"], subject_id=subject, name="",
                     period_id=c["period"], created_by=ctx.actor.id, created_at=now())
    _details(a, {"name": "", **given})
    store().assessments.add(a)
    return a


def change(ctx: Context, key: UUID, given: dict[str, Any], *, as_staff: bool) -> e.Assessment:
    a = assessment(ctx, key, as_staff=as_staff)
    _details(a, given)
    store().assessments.save(a)
    return a


def remove(ctx: Context, key: UUID, *, as_staff: bool) -> None:
    a = assessment(ctx, key, as_staff=as_staff)
    if a.status == e.PUBLISHED:
        raise Refused("assessment_published")
    if any(s.marks is not None for s in store().scores.of(a.id)):
        raise Refused("assessment_marked")
    store().assessments.remove(a.id)


def mark(ctx: Context, key: UUID, rows: list[dict[str, Any]], *, as_staff: bool) -> e.Assessment:
    """Set marks: [{student, marks, absent, comment}]. A published assessment's marks change only by the office."""
    a = assessment(ctx, key, as_staff=as_staff)
    if a.status == e.PUBLISHED and not as_staff:
        raise Refused("assessment_published")
    sitting = {s["id"] for s in enrolment.in_class(a.class_id)}
    at = now()
    for raw in rows:
        student = as_uuid(raw.get("student"), "marks")
        if student not in sitting:
            raise Rejected("marks", "not_in_gradebook_class")
        absent = bool(raw.get("absent"))
        got = None if absent or raw.get("marks") in (None, "") else rules.amount(raw["marks"], "marks", 0 * HUNDRED,
                                                                                    a.out_of)
        comment = rules.text(raw.get("comment"), "marks", 300)
        s = store().scores.find(a.id, student)
        if s is None:
            store().scores.add(e.Score(id=new_id(), assessment_id=a.id, student_id=student, marks=got, absent=absent,
                                       comment=comment, by=ctx.actor.id, at=at))
        else:
            s.marks, s.absent, s.comment, s.by, s.at = got, absent, comment, ctx.actor.id, at
            store().scores.save(s)
    return a


def publish(ctx: Context, key: UUID, *, as_staff: bool, undo: bool = False) -> e.Assessment:
    a = assessment(ctx, key, as_staff=as_staff)
    if undo:
        if not as_staff:
            raise Refused("not_your_subject")
        a.status, a.published_at = e.DRAFT, None
        store().assessments.save(a)
        return a
    if a.status == e.PUBLISHED:
        return a
    a.status, a.published_at = e.PUBLISHED, now()
    store().assessments.save(a)
    ctx.emit(Published(assessment=a.id, class_id=a.class_id, container=a.container_id))
    return a


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
