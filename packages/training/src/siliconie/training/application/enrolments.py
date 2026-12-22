"""Enrolments: added by staff, or asked for by members and decided by their manager or HR; then completed (with a
certificate and skills) or failed, and rated by the trainee."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import courses
from .events import Decided, Due, Enrolled, Finished, Requested
from .ports import as_uuid, certificates, manager_of, now, skill_sources, store, team_of, today

REMIND = "training.due.remind"
MOST_AT_ONCE = 200


def enrolment(ctx: Context, enrolment_id: Any, *, lock: bool = False) -> e.Enrolment:
    key = as_uuid(enrolment_id, "id") or new_id()
    found = (store().enrolments.locked if lock else store().enrolments.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_enrolment")
    return found


def _seat(ctx: Context, c: e.Course, session_id: Any, taking: int = 1) -> UUID | None:
    if session_id in (None, ""):
        return None
    s = courses.session(ctx, session_id, lock=True)
    if s.course_id != c.id:
        raise Refused("no_such_session")
    if s.status != e.SCHEDULED:
        raise Refused("session_finished")
    if s.seats is not None and store().enrolments.taken(s.id) + taking > s.seats:
        raise Refused("session_full")
    return s.id


def _plan(x: e.Enrolment) -> None:
    if x.due_on is None:
        return
    at = datetime.combine(x.due_on - timedelta(days=7), time(6), tzinfo=timezone.utc)
    if at > now():
        jobs.schedule(REMIND, {"id": str(x.id), "due_on": x.due_on.isoformat()}, container=x.container_id, at=at,
                      key=f"training:due:{x.id}:{x.due_on}")


def add(ctx: Context, course_id: Any, people: Any, *, session: Any = None, due_on: Any = None) -> list[e.Enrolment]:
    """Enrol people; anyone already going stays as they are (and is answered)."""
    c = courses.course(ctx, course_id, usable=True)
    if not isinstance(people, list) or not 1 <= len(people) <= MOST_AT_ONCE:
        raise Rejected("people", "invalid_people")
    if due_on is not None and due_on < today():
        raise Rejected("due_on", "due_in_the_past")
    wanted = []
    for p in people:
        who = as_uuid(p, "people")
        if not containers.is_member(who, ctx.container.id, through_ancestors=True):
            raise Rejected("people", "training_not_a_member")
        if who not in wanted:
            wanted.append(who)
    fresh = [p for p in wanted if store().enrolments.find(c.id, p, (e.ENROLLED,)) is None]
    seat = _seat(ctx, c, session, len(fresh))
    out = []
    for p in wanted:
        x = store().enrolments.find(c.id, p, e.GOING)
        if x is not None and x.status == e.ENROLLED:
            out.append(x)
            continue
        made = x is None
        if made:
            x = e.Enrolment(id=new_id(), container_id=c.container_id, course_id=c.id, person_id=p,
                            status=e.ENROLLED, created_at=now())
        x.status, x.session_id, x.due_on, x.added_by, x.decided_by = e.ENROLLED, seat, due_on, ctx.actor.id, \
            ctx.actor.id
        (store().enrolments.add if made else store().enrolments.save)(x)
        _plan(x)
        ctx.emit(Enrolled(enrolment=x.id, course=c.id, person=p, container=c.container_id))
        out.append(x)
    return out


def request(ctx: Context, course_id: Any, session: Any, reason: Any) -> e.Enrolment:
    c = courses.course(ctx, course_id, usable=True)
    if not c.open_to_requests:
        raise Refused("course_closed_to_requests")
    if store().enrolments.find(c.id, ctx.actor.id, e.GOING) is not None:
        raise Refused("already_in_course")
    seat = _seat(ctx, c, session)
    x = e.Enrolment(id=new_id(), container_id=c.container_id, course_id=c.id, person_id=ctx.actor.id,
                    status=e.REQUESTED, session_id=seat, reason=rules.text(reason, "reason", 1000),
                    added_by=ctx.actor.id, created_at=now())
    store().enrolments.add(x)
    ctx.emit(Requested(enrolment=x.id, person=x.person_id, container=x.container_id,
                       manager=manager_of(x.container_id, x.person_id)))
    return x


def decide(ctx: Context, enrolment_id: Any, approve: bool, reason: Any, *, as_staff: bool) -> e.Enrolment:
    """A request, by HR or the person's manager: never their own."""
    x = enrolment(ctx, enrolment_id, lock=True)
    if not as_staff and x.person_id not in team_of(x.container_id, ctx.actor.id):
        raise Refused("no_such_enrolment")
    if x.person_id == ctx.actor.id:
        raise Refused("decide_your_own")
    if x.status != e.REQUESTED:
        raise Refused("not_requested")
    said = rules.text(reason, "reason", 1000, needed=not approve)
    if approve:
        if x.session_id is not None:
            s = store().sessions.locked(x.session_id)
            if s.seats is not None and store().enrolments.taken(s.id) + 1 > s.seats:
                raise Refused("session_full")
        x.status = e.ENROLLED
    else:
        x.status, x.reason = e.DECLINED, said
    x.decided_by = ctx.actor.id
    store().enrolments.save(x)
    _plan(x)
    ctx.emit(Decided(enrolment=x.id, person=x.person_id, container=x.container_id, status=x.status))
    return x


def move(ctx: Context, enrolment_id: Any, session: Any, due_on: Any = None) -> e.Enrolment:
    x = enrolment(ctx, enrolment_id, lock=True)
    if x.status not in e.GOING:
        raise Refused("enrolment_finished")
    c = store().courses.get(x.course_id)
    if session is not None:
        x.session_id = None if session == "" else _seat(ctx, c, session)
    if due_on is not None:
        if due_on < today():
            raise Rejected("due_on", "due_in_the_past")
        x.due_on = due_on
    store().enrolments.save(x)
    _plan(x)
    return x


def withdraw(ctx: Context, enrolment_id: Any, reason: Any, *, as_staff: bool) -> e.Enrolment:
    x = enrolment(ctx, enrolment_id, lock=True)
    if not as_staff and x.person_id != ctx.actor.id:
        raise Refused("no_such_enrolment")
    if x.status not in e.GOING:
        raise Refused("enrolment_finished")
    x.status, x.reason = e.WITHDRAWN, rules.text(reason, "reason", 1000, needed=as_staff)
    store().enrolments.save(x)
    return x


def _expires(c: e.Course) -> Any:
    months = c.certificate.get("valid_months")
    if not months:
        return None
    d = today()
    month = d.month - 1 + months
    year, month = d.year + month // 12, month % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return d.replace(year=year, month=month, day=day)
        except ValueError:
            continue
    return None


def finish(ctx: Context, enrolment_id: Any, score: Any, passed: bool | None = None) -> e.Enrolment:
    """Completed or failed. With a pass mark the score decides; otherwise ``passed`` does (yes by default). Passing
    keeps the course's certificate and skills for them, where credentials and skills are installed."""
    x = enrolment(ctx, enrolment_id, lock=True)
    if x.status != e.ENROLLED:
        raise Refused("not_in_course")
    c = store().courses.get(x.course_id)
    x.score = rules.number(score, "score", "invalid_score", 100) if score not in (None, "") else None
    if c.pass_mark is not None:
        if x.score is None:
            raise Rejected("score", "required")
        ok = x.score >= c.pass_mark
    else:
        ok = True if passed is None else bool(passed)
    x.status, x.completed_at = (e.COMPLETED if ok else e.FAILED), now()
    if ok:
        evidence = f"Passed {c.title}"
        for skill in c.skills:
            for s in skill_sources():
                s.hold(ctx, x.person_id, skill["skill"], skill["level"], evidence)
        if c.certificate:
            given = {"title": c.certificate.get("title") or c.title, "issuer": c.provider or "",
                     "starts_on": today().isoformat()}
            ends = _expires(c)
            if ends:
                given["expires_on"] = ends.isoformat()
            for source in certificates():
                x.certificate_id = source.issue(ctx, x.person_id, given, c.certificate.get("kind")) or \
                    x.certificate_id
    store().enrolments.save(x)
    ctx.emit(Finished(enrolment=x.id, course=c.id, person=x.person_id, container=x.container_id, status=x.status,
                      certificate=x.certificate_id))
    return x


def rate(ctx: Context, enrolment_id: Any, rating: Any, comment: Any) -> e.Enrolment:
    x = enrolment(ctx, enrolment_id, lock=True)
    if x.person_id != ctx.actor.id:
        raise Refused("no_such_enrolment")
    if x.status not in e.DONE:
        raise Refused("not_finished")
    if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
        raise Rejected("rating", "invalid_rating")
    x.rating, x.comment = rating, rules.text(comment, "comment", 2000)
    store().enrolments.save(x)
    return x


def remind(ctx: Context, enrolment_id: Any, due_on: str) -> bool:
    x = store().enrolments.get(as_uuid(enrolment_id, "id") or new_id())
    if x is None or x.status not in e.GOING or x.due_on is None or x.due_on.isoformat() != due_on:
        return False
    ctx.emit(Due(enrolment=x.id, person=x.person_id, container=x.container_id))
    return True
