"""Classes: a group of one stage of a programme, in a year or term; and its subjects with their teachers. A new
class takes every subject its stage's curriculum lists; more can be added from the curriculum, or freely where the
place does not keep to it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import periods, programmes
from .events import ClassChanged, TeacherAssigned
from .ports import as_uuid, now, store, used

MOST_SUBJECTS = 40


def class_group(ctx: Context, key: UUID) -> e.ClassGroup:
    found = store().classes.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_class")
    return found


def _teacher(ctx: Context, raw: Any, field: str) -> UUID | None:
    person = as_uuid(raw, field)
    if person is not None and not containers.is_member(person, ctx.container.id, through_ancestors=True):
        raise Rejected(field, "teacher_not_a_member")
    return person


def _named(c: e.ClassGroup) -> None:
    other = store().classes.named(c.period_id, c.name)
    if other is not None and other.id != c.id:
        raise Rejected("label", "class_name_taken")


def create(ctx: Context, given: dict[str, Any]) -> e.ClassGroup:
    period = periods.period(ctx, as_uuid(given.get("period"), "period") or _missing("period"))
    if period.status == e.CLOSED:
        raise Rejected("period", "class_period_closed")
    p = programmes.programme(ctx, as_uuid(given.get("programme"), "programme") or _missing("programme"))
    if not p.active:
        raise Rejected("programme", "programme_inactive")
    stage = rules.whole(given.get("stage"), "stage", 1, p.stages)
    label = rules.text(given.get("label"), "label", 20)
    c = e.ClassGroup(id=new_id(), container_id=ctx.container.id, period_id=period.id, programme_id=p.id, stage=stage,
                     label=label, name=rules.text(given.get("name"), "name", 60) or rules.class_name(
                         p.stage_label, stage, label), room=rules.text(given.get("room"), "room", 40),
                     capacity=rules.whole(given["capacity"], "capacity", 1, 5000) if given.get("capacity") else None,
                     teacher_id=_teacher(ctx, given.get("teacher"), "teacher"), created_at=now())
    _named(c)
    store().classes.add(c)
    for x in store().entries.of(p.id, stage):
        store().teachings.add(e.Teaching(id=new_id(), class_id=c.id, subject_id=x.subject_id, position=x.position))
    ctx.emit(ClassChanged(class_id=c.id, container=c.container_id, removed=False))
    if c.teacher_id:
        ctx.emit(TeacherAssigned(class_id=c.id, container=c.container_id, teacher=c.teacher_id, subject=None,
                                 by=ctx.actor.id))
    return c


def change(ctx: Context, key: UUID, given: dict[str, Any]) -> e.ClassGroup:
    c = class_group(ctx, key)
    before = c.teacher_id
    if "label" in given:
        c.label = rules.text(given["label"], "label", 20)
    if "name" in given or "label" in given:
        p = store().programmes.get(c.programme_id)
        c.name = rules.text(given.get("name"), "name", 60) or rules.class_name(p.stage_label, c.stage, c.label)
    if "room" in given:
        c.room = rules.text(given["room"], "room", 40)
    if "capacity" in given:
        c.capacity = rules.whole(given["capacity"], "capacity", 1, 5000) if given["capacity"] else None
    if "teacher" in given:
        c.teacher_id = _teacher(ctx, given["teacher"], "teacher")
    if "active" in given:
        c.active = bool(given["active"])
    _named(c)
    store().classes.save(c)
    ctx.emit(ClassChanged(class_id=c.id, container=c.container_id, removed=False))
    if c.teacher_id and c.teacher_id != before:
        ctx.emit(TeacherAssigned(class_id=c.id, container=c.container_id, teacher=c.teacher_id, subject=None,
                                 by=ctx.actor.id))
    return c


def remove(ctx: Context, key: UUID) -> None:
    c = class_group(ctx, key)
    if used("class", c.id):
        raise Refused("class_in_use")
    for t in store().teachings.of(c.id):
        store().teachings.remove(t.id)
    store().classes.remove(c.id)
    ctx.emit(ClassChanged(class_id=c.id, container=c.container_id, removed=True))


def add_subject(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Teaching:
    c = class_group(ctx, key)
    s = programmes.subject(ctx, as_uuid(given.get("subject"), "subject") or _missing("subject"))
    if store().teachings.find(c.id, s.id):
        raise Rejected("subject", "class_takes_subject")
    if ctx.settings("academics.keep_to_curriculum") and store().entries.find(c.programme_id, c.stage, s.id) is None:
        raise Rejected("subject", "subject_not_in_curriculum")
    if len(store().teachings.of(c.id)) >= MOST_SUBJECTS:
        raise Refused("too_many_subjects")
    t = e.Teaching(id=new_id(), class_id=c.id, subject_id=s.id, teacher_id=_teacher(ctx, given.get("teacher"),
                   "teacher"), hours=rules.amount(given.get("hours"), "hours", 60),
                   position=len(store().teachings.of(c.id)))
    store().teachings.add(t)
    if t.teacher_id:
        ctx.emit(TeacherAssigned(class_id=c.id, container=c.container_id, teacher=t.teacher_id, subject=s.id,
                                 by=ctx.actor.id))
    return t


def _teaching(ctx: Context, key: UUID) -> tuple[e.Teaching, e.ClassGroup]:
    t = store().teachings.get(key)
    c = store().classes.get(t.class_id) if t else None
    if t is None or c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_teaching")
    return t, c


def assign(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Teaching:
    t, c = _teaching(ctx, key)
    before = t.teacher_id
    if "teacher" in given:
        t.teacher_id = _teacher(ctx, given["teacher"], "teacher")
    if "hours" in given:
        t.hours = rules.amount(given["hours"], "hours", 60)
    store().teachings.save(t)
    if t.teacher_id and t.teacher_id != before:
        ctx.emit(TeacherAssigned(class_id=c.id, container=c.container_id, teacher=t.teacher_id,
                                 subject=t.subject_id, by=ctx.actor.id))
    return t


def drop_subject(ctx: Context, key: UUID) -> None:
    t, _ = _teaching(ctx, key)
    store().teachings.remove(t.id)


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
