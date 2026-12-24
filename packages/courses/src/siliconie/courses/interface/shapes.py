"""How courses are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import building, learning
from ..application.ports import store
from ..domain import entities as e


def course(c: e.Course) -> dict[str, Any]:
    lessons = store().lessons.of(c.id)
    return {"id": c.id, "title": c.title, "summary": c.summary, "picture": c.picture, "in_order": c.in_order,
            "open_to_enrol": c.open_to_enrol, "status": c.status, "lessons": len(lessons),
            "minutes": sum(x.minutes or 0 for x in lessons), "published_at": c.published_at}


def lesson_brief(x: e.Lesson, state: str | None = None) -> dict[str, Any]:
    out = {"id": x.id, "title": x.title, "kind": x.kind, "minutes": x.minutes, "quiz": x.quiz_id}
    if state is not None:
        out["state"] = state
    return out


def outline(c: e.Course, learner: e.Learner | None = None, *, staff: bool = False) -> dict[str, Any]:
    states = learning.states(c, learner) if learner or not staff else {}
    units = [{"id": u.id, "title": u.title,
              "lessons": [lesson_brief(x, None if staff else states.get(x.id, "locked")) for x in xs]}
             for u, xs in building.outline(c.id)]
    out = {**course(c), "units": units}
    if learner is not None:
        out["progress"] = learning.progress(c, learner)
    return out


def lesson(x: e.Lesson) -> dict[str, Any]:
    return {**lesson_brief(x), "unit": x.unit_id, "course": x.course_id, "body": x.body, "video": x.video,
            "position": x.position}
