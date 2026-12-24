"""Enrolling a student in a programme, placing them in a class, and moving a class up a year."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.academics.interface import api as academics
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import students
from .events import EnrolmentChanged, Placed
from .ports import as_uuid, store

MOVES = {"suspend": (e.ACTIVE,), "resume": (e.SUSPENDED,), "withdraw": (e.ACTIVE, e.SUSPENDED),
         "graduate": (e.ACTIVE,), "transfer": (e.ACTIVE, e.SUSPENDED)}
BECOMES = {"suspend": e.SUSPENDED, "resume": e.ACTIVE, "withdraw": e.WITHDRAWN, "graduate": e.GRADUATED,
           "transfer": e.TRANSFERRED}


def _here(ctx: Context, found: dict[str, Any] | None, field: str, code: str) -> dict[str, Any]:
    if found is None or found["container"] != ctx.container.id:
        raise Rejected(field, code)
    return found


def enrol(ctx: Context, student_id: UUID, given: dict[str, Any]) -> e.Enrolment:
    s = students.student(ctx, student_id)
    if not s.active:
        raise Refused("student_inactive")
    p = _here(ctx, academics.programme(as_uuid(given.get("programme"), "programme") or _missing("programme")),
              "programme", "no_such_programme_here")
    stage = given.get("stage") or 1
    if not isinstance(stage, int) or not 1 <= stage <= p["stages"]:
        raise Rejected("stage", "out_of_range")
    period = _here(ctx, academics.period(as_uuid(given.get("period"), "period") or _missing("period")), "period",
                   "no_such_period_here")
    if store().enrolments.live(s.id, p["id"]):
        raise Refused("already_in_programme")
    x = e.Enrolment(id=new_id(), container_id=ctx.container.id, student_id=s.id, programme_id=p["id"], stage=stage,
                    period_id=period["id"], started_on=given.get("started_on") or date.today())
    store().enrolments.add(x)
    ctx.emit(EnrolmentChanged(enrolment=x.id, student=s.id, container=x.container_id, status=x.status, stage=stage))
    return x


def _enrolment(ctx: Context, key: UUID) -> e.Enrolment:
    x = store().enrolments.get(key)
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_enrolment")
    return x


def move(ctx: Context, key: UUID, action: str, reason: str) -> e.Enrolment:
    x = _enrolment(ctx, key)
    if action not in MOVES:
        raise Rejected("action", "invalid_enrolment_action")
    if x.status not in MOVES[action]:
        raise Refused("enrolment_cannot_move")
    x.status, x.reason = BECOMES[action], rules.text(reason, "reason", 2000)
    if x.status in e.ENDED:
        x.ended_on = date.today()
        for p in store().placements.of_student(x.student_id):
            if p.enrolment_id == x.id and p.status == e.SITTING:
                p.status, p.ended_on = e.LEFT, date.today()
                store().placements.save(p)
        if not any(o.status in (e.ACTIVE, e.SUSPENDED) for o in store().enrolments.of(x.student_id) if o.id != x.id):
            s = store().students.get(x.student_id)
            s.active, s.left_on = False, date.today()
            store().students.save(s)
    store().enrolments.save(x)
    ctx.emit(EnrolmentChanged(enrolment=x.id, student=x.student_id, container=x.container_id, status=x.status,
                              stage=x.stage))
    return x


def place(ctx: Context, student_id: UUID, class_id: UUID, *, quiet: bool = False) -> e.Placement:
    """Put a student in a class of their programme and stage; a class they sit in for the same year or term is
    left for it."""
    s = students.student(ctx, student_id)
    c = _here(ctx, academics.class_of(class_id), "class", "no_such_class_here")
    if not c["active"]:
        raise Rejected("class", "class_inactive")
    x = store().enrolments.live(s.id, c["programme"])
    if x is None or x.status != e.ACTIVE:
        raise Rejected("class", "not_enrolled_in_programme")
    if x.stage != c["stage"]:
        raise Rejected("class", "class_of_another_stage")
    before = store().placements.sitting(s.id, c["period"])
    if before is not None and before.class_id == c["id"]:
        return before
    if c["capacity"] and store().placements.counted(class_id=c["id"]) >= c["capacity"]:
        raise Refused("class_full")
    if before is not None:
        before.status, before.ended_on = e.MOVED, date.today()
        store().placements.save(before)
    p = e.Placement(id=new_id(), container_id=ctx.container.id, student_id=s.id, enrolment_id=x.id,
                    class_id=c["id"], period_id=c["period"], placed_on=date.today())
    store().placements.add(p)
    if not quiet:
        ctx.emit(Placed(placement=p.id, student=s.id, class_id=c["id"], container=p.container_id, by=ctx.actor.id))
    return p


def unplace(ctx: Context, key: UUID) -> None:
    p = store().placements.get(key)
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_placement")
    if p.status == e.SITTING:
        p.status, p.ended_on = e.LEFT, date.today()
        store().placements.save(p)


def promote(ctx: Context, from_class: UUID, to_class: UUID | None, *, leave: list[UUID]) -> dict[str, int]:
    """Move a class's students on: each goes up a stage into ``to_class`` (a class of the next stage, usually next
    year); with no class, from the programme's last stage, they graduate. Students in ``leave`` stay where they
    are (to repeat the year)."""
    a = _here(ctx, academics.class_of(from_class), "from_class", "no_such_class_here")
    p = academics.programme(a["programme"])
    b = None
    if to_class is not None:
        b = _here(ctx, academics.class_of(to_class), "to_class", "no_such_class_here")
        if b["programme"] != a["programme"] or b["stage"] != a["stage"] + 1:
            raise Rejected("to_class", "not_the_next_stage")
        if b["period"] == a["period"]:
            raise Rejected("to_class", "same_year_or_term")
    elif a["stage"] < p["stages"]:
        raise Rejected("to_class", "required")
    moved = graduated = kept = 0
    for seat in store().placements.in_class(a["id"]):
        if seat.student_id in leave:
            kept += 1
            continue
        x = store().enrolments.get(seat.enrolment_id)
        if x is None or x.status != e.ACTIVE:
            continue
        if b is None:
            move(ctx, x.id, "graduate", "")
            graduated += 1
            continue
        x.stage = b["stage"]
        store().enrolments.save(x)
        ctx.emit(EnrolmentChanged(enrolment=x.id, student=x.student_id, container=x.container_id, status=x.status,
                                  stage=x.stage))
        place(ctx, seat.student_id, b["id"], quiet=True)
        moved += 1
    return {"moved": moved, "graduated": graduated, "kept": kept}


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
