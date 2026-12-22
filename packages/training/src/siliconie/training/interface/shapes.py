"""How training is shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application import courses
from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def course(c: e.Course, *, counts: bool = False) -> dict[str, Any]:
    out = {"id": c.id, "title": c.title, "description": c.description, "provider": c.provider, "mode": c.mode,
           "hours": c.hours, "cost": c.cost, "currency": c.currency, "pass_mark": c.pass_mark, "skills": c.skills,
           "certificate": c.certificate or None, "open_to_requests": c.open_to_requests, "status": c.status,
           "created_at": c.created_at}
    return {**out, **courses.summary(c)} if counts else out


def session(s: e.Session) -> dict[str, Any]:
    return {"id": s.id, "course": s.course_id, "starts_at": s.starts_at, "ends_at": s.ends_at, "where": s.where,
            "trainer": s.trainer, "seats": s.seats, "taken": store().enrolments.taken(s.id), "status": s.status,
            "note": s.note}


def enrolments(found: list[e.Enrolment]) -> list[dict[str, Any]]:
    who = names(x.person_id for x in found)
    titled = {c.id: c.title for c in store().courses.many({x.course_id for x in found})}
    held = {s.id: s for s in store().sessions.many({x.session_id for x in found if x.session_id})}
    return [{"id": x.id, "course": x.course_id, "title": titled.get(x.course_id, ""), "person": x.person_id,
             "name": who.get(x.person_id, ""), "status": x.status, "session": x.session_id,
             "starts_at": held[x.session_id].starts_at if x.session_id in held else None, "due_on": x.due_on,
             "reason": x.reason, "score": x.score, "completed_at": x.completed_at, "certificate": x.certificate_id,
             "rating": x.rating, "comment": x.comment, "created_at": x.created_at} for x in found]
