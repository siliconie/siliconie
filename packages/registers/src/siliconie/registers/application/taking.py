"""Taking a register: everyone who sits in the class is marked; those not named are present. Teachers take their
own classes' registers within a few days; staff take or correct any."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.academics.interface import api as academics
from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import Absent, Taken
from .ports import as_uuid, now, store


def _class(ctx: Context, class_id: UUID) -> dict[str, Any]:
    c = academics.class_of(class_id)
    if c is None or c["container"] != ctx.container.id:
        raise Refused("no_such_register_class")
    return c


def may_take(ctx: Context, c: dict[str, Any], subject: UUID | None, day: date, *, as_staff: bool) -> None:
    if day > date.today():
        raise Rejected("day", "register_day_ahead")
    period = academics.period(c["period"])
    if period and not period["start_on"] <= day <= period["end_on"]:
        raise Rejected("day", "register_day_outside_period")
    if as_staff:
        return
    mine = c["teacher"] == ctx.actor.id if subject is None else academics.teaches(ctx.actor.id, c["id"], subject)
    if not mine:
        raise Refused("not_your_register")
    if day < date.today() - timedelta(days=int(ctx.settings("registers.days_to_correct"))):
        raise Refused("register_too_old")


def take(ctx: Context, given: dict[str, Any], *, as_staff: bool) -> e.Register:
    c = _class(ctx, as_uuid(given.get("class_id"), "class_id") or _missing("class_id"))
    subject = as_uuid(given.get("subject"), "subject")
    if subject is not None and not any(s["subject"] == subject for s in academics.subjects_of(c["id"])):
        raise Rejected("subject", "class_has_no_such_subject")
    day = given.get("day") or date.today()
    may_take(ctx, c, subject, day, as_staff=as_staff)
    sitting = {s["id"] for s in enrolment.in_class(c["id"])}
    named: dict[UUID, dict[str, Any]] = {}
    for raw in given.get("marks") or []:
        student = as_uuid(raw.get("student"), "marks")
        if student not in sitting:
            raise Rejected("marks", "not_in_this_class")
        status = raw.get("status") or e.PRESENT
        if status not in e.MARKS:
            raise Rejected("marks", "invalid_mark")
        late = raw.get("minutes_late")
        if late is not None and (status != e.LATE or not isinstance(late, int) or not 0 < late <= 600):
            raise Rejected("marks", "invalid_minutes_late")
        note = str(raw.get("note") or "").strip()
        if len(note) > 500:
            raise Rejected("marks", "too_long")
        named[student] = {"status": status, "minutes_late": late, "note": note}
    at = now()
    r = store().registers.find(c["id"], day, subject)
    if r is None:
        r = e.Register(id=new_id(), container_id=ctx.container.id, class_id=c["id"], day=day, subject_id=subject,
                       taken_by=ctx.actor.id, taken_at=at, changed_at=at)
        store().registers.add(r)
        before: dict[UUID, e.Mark] = {}
    else:
        r.changed_at = at
        store().registers.save(r)
        before = {m.student_id: m for m in store().marks.of(r.id)}
    for student in sitting | set(before):
        want = named.get(student) or ({"status": before[student].status, "minutes_late": before[student].minutes_late,
                                       "note": before[student].note} if student in before else
                                      {"status": e.PRESENT, "minutes_late": None, "note": ""})
        m = before.get(student)
        if m is None:
            m = e.Mark(id=new_id(), register_id=r.id, student_id=student, **want)
            store().marks.add(m)
        else:
            m.status, m.minutes_late, m.note = want["status"], want["minutes_late"], want["note"]
            store().marks.save(m)
        if m.status == e.ABSENT and not m.told:
            m.told = True
            store().marks.save(m)
            ctx.emit(Absent(mark=m.id, student=student, class_id=c["id"], container=r.container_id, day=day.isoformat()))
    ctx.emit(Taken(register=r.id, class_id=c["id"], container=r.container_id, day=day.isoformat()))
    return r


def excuse(ctx: Context, register_id: UUID, student: UUID, note: str) -> e.Mark:
    """Staff mark an absence or lateness excused, with why, once they know."""
    r = store().registers.get(register_id)
    if r is None or r.container_id != ctx.container.id:
        raise Refused("no_such_register")
    m = next((x for x in store().marks.of(r.id) if x.student_id == student), None)
    if m is None:
        raise Rejected("student", "not_in_this_register")
    if m.status not in (e.ABSENT, e.LATE):
        raise Refused("nothing_to_excuse")
    m.status, m.minutes_late, m.note = e.EXCUSED, None, str(note or "").strip()[:500]
    store().marks.save(m)
    return m


def tally(marks: list[e.Mark]) -> dict[str, Any]:
    counts = Counter(m.status for m in marks)
    out: dict[str, Any] = {k: counts.get(k, 0) for k in e.MARKS}
    total = sum(out.values())
    out["total"] = total
    out["rate"] = (Decimal(out[e.PRESENT] + out[e.LATE]) * 100 / total).quantize(Decimal("0.1")) if total else None
    return out


def summary(ctx: Context, class_id: UUID, start: date, end: date, subject: UUID | None) -> dict[str, Any]:
    c = _class(ctx, class_id)
    if end < start or (end - start).days > 400:
        raise Rejected("end", "invalid_register_range")
    registers = [r for r in store().registers.of_class(c["id"], start, end) if r.subject_id == subject]
    marks = store().marks.of_registers({r.id for r in registers})
    people = {s["id"]: s for s in enrolment.in_class(c["id"])}
    by: dict[UUID, list[e.Mark]] = {}
    for m in marks:
        by.setdefault(m.student_id, []).append(m)
    for sid in people:
        by.setdefault(sid, [])
    rows = []
    for sid, found in by.items():
        s = people.get(sid) or enrolment.student(sid) or {"name": "", "number": ""}
        rows.append({"student": sid, "name": s["name"], "number": s["number"], **tally(found)})
    rows.sort(key=lambda x: x["name"].casefold())
    return {"class": c["id"], "class_name": c["name"], "registers": len(registers), "students": rows,
            "overall": tally(marks)}


def of_student(student: UUID, start: date, end: date) -> dict[str, Any]:
    pairs = store().marks.of_student(student, start, end)
    return {**tally([m for m, _ in pairs]), "missed": [
        {"day": r.day, "status": m.status, "note": m.note, "minutes_late": m.minutes_late,
         "class": r.class_id, "subject": r.subject_id} for m, r in pairs if m.status not in (e.PRESENT,)]}


def _missing(field: str) -> UUID:
    raise Rejected(field, "required")
