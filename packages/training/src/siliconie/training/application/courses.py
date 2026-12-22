"""Courses a place offers, and the sessions that run them."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, skill_sources, store

FIELDS = ("title", "description", "provider", "mode", "hours", "cost", "currency", "pass_mark", "skills",
          "certificate", "open_to_requests")


def course(ctx: Context, course_id: Any, *, usable: bool = False) -> e.Course:
    found = store().courses.get(as_uuid(course_id, "course") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_course")
    if usable and found.status != e.ACTIVE:
        raise Refused("course_retired")
    return found


def _apply(ctx: Context, c: e.Course, given: dict[str, Any]) -> None:
    if "title" in given:
        c.title = rules.text(given["title"], "title", 200, needed=True)
    for name, most in (("description", 20000), ("provider", 200)):
        if name in given:
            setattr(c, name, rules.text(given[name], name, most))
    if "mode" in given:
        if given["mode"] not in e.MODES:
            raise Rejected("mode", "invalid_course_mode")
        c.mode = given["mode"]
    if "hours" in given:
        c.hours = rules.number(given["hours"], "hours", "invalid_course_hours", Decimal(10000))
    if "cost" in given:
        c.cost = rules.number(given["cost"], "cost", "invalid_pay", Decimal("1e12"))
    if "currency" in given:
        c.currency = rules.currency(given["currency"])
    if c.cost is not None and not c.currency:
        raise Rejected("currency", "required")
    if "pass_mark" in given:
        c.pass_mark = rules.number(given["pass_mark"], "pass_mark", "invalid_pass_mark", Decimal(100))
    if "skills" in given:
        c.skills = rules.skills(given["skills"])
        for x in c.skills:
            if any(not s.check(ctx, x["skill"]) for s in skill_sources()):
                raise Rejected("skills", "no_such_skill")
    if "certificate" in given:
        c.certificate = rules.certificate(given["certificate"])
    if "open_to_requests" in given:
        c.open_to_requests = bool(given["open_to_requests"])


def create(ctx: Context, given: dict[str, Any]) -> e.Course:
    c = e.Course(id=new_id(), container_id=ctx.container.id, title="", created_at=now())
    _apply(ctx, c, {"title": given.get("title", ""), **{k: v for k, v in given.items() if k in FIELDS}})
    store().courses.add(c)
    return c


def change(ctx: Context, course_id: Any, given: dict[str, Any]) -> e.Course:
    c = course(ctx, course_id)
    _apply(ctx, c, {k: v for k, v in given.items() if k in FIELDS})
    store().courses.save(c)
    return c


def retire(ctx: Context, course_id: Any, retired: bool) -> e.Course:
    """Retired: no new enrolments; those under way finish."""
    c = course(ctx, course_id)
    c.status = e.RETIRED if retired else e.ACTIVE
    store().courses.save(c)
    return c


# -- sessions -------------------------------------------------------------------------------------------------------
def session(ctx: Context, session_id: Any, *, lock: bool = False) -> e.Session:
    key = as_uuid(session_id, "session") or new_id()
    found = (store().sessions.locked if lock else store().sessions.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_session")
    return found


def _times(s: e.Session, given: dict[str, Any]) -> None:
    if "starts_at" in given and given["starts_at"] is not None:
        s.starts_at = given["starts_at"]
    if "ends_at" in given and given["ends_at"] is not None:
        s.ends_at = given["ends_at"]
    if s.ends_at <= s.starts_at or s.ends_at - s.starts_at > timedelta(days=366):
        raise Rejected("ends_at", "ends_before_it_starts")
    for name, most in (("where", 500), ("trainer", 200), ("note", 2000)):
        if name in given:
            setattr(s, name, rules.text(given[name], name, most))
    if "seats" in given:
        seats = given["seats"]
        if seats is not None and (not isinstance(seats, int) or not 1 <= seats <= 10000):
            raise Rejected("seats", "invalid_seats")
        if seats is not None and store().enrolments.taken(s.id) > seats:
            raise Refused("session_full")
        s.seats = seats


def add_session(ctx: Context, course_id: Any, given: dict[str, Any]) -> e.Session:
    c = course(ctx, course_id, usable=True)
    if not given.get("starts_at") or not given.get("ends_at"):
        raise Rejected("starts_at", "required")
    s = e.Session(id=new_id(), container_id=c.container_id, course_id=c.id, starts_at=given["starts_at"],
                  ends_at=given["ends_at"])
    _times(s, given)
    store().sessions.add(s)
    return s


def change_session(ctx: Context, session_id: Any, given: dict[str, Any]) -> e.Session:
    s = session(ctx, session_id, lock=True)
    if s.status != e.SCHEDULED:
        raise Refused("session_finished")
    _times(s, given)
    store().sessions.save(s)
    return s


def end_session(ctx: Context, session_id: Any, status: str, note: Any = "") -> e.Session:
    """Held, or cancelled: then those enrolled in it stay enrolled in the course, for another session."""
    s = session(ctx, session_id, lock=True)
    if s.status != e.SCHEDULED:
        raise Refused("session_finished")
    if status not in (e.HELD, e.CANCELLED):
        raise Rejected("status", "invalid_session_status")
    s.status, s.note = status, rules.text(note, "note", 2000, needed=status == e.CANCELLED) or s.note
    store().sessions.save(s)
    if status == e.CANCELLED:
        for x in store().enrolments.of(s.container_id, session=s.id):
            if x.status in e.GOING:
                x.session_id = None
                store().enrolments.save(x)
    return s


def summary(c: e.Course) -> dict[str, Any]:
    found = store().enrolments.of(c.container_id, course=c.id)
    counts = {k: 0 for k in e.ENROLMENT_STATUSES}
    for x in found:
        counts[x.status] += 1
    from .ports import today

    late = sum(1 for x in found if x.status in e.GOING and x.due_on and x.due_on < today())
    rated = [x.rating for x in found if x.rating]
    return {"counts": counts, "overdue": late,
            "rating": round(Decimal(sum(rated)) / len(rated), 2) if rated else None}
