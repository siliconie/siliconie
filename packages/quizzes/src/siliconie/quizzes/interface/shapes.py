"""How quizzes and attempts are shown in answers."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from siliconie.identity.interface import api as identity
from siliconie.questions.interface import api as questions

from ..application import taking
from ..application.ports import now
from ..domain import entities as e


def quiz(q: e.Quiz, *, staff: bool = True) -> dict[str, Any]:
    out = {"id": q.id, "title": q.title, "description": q.description, "mode": q.mode,
           "questions": len(q.items) if q.pool_id is None else q.draw, "minutes": q.minutes, "tries": q.tries,
           "pass_percent": q.pass_percent, "feedback": q.feedback, "show_answers": q.show_answers,
           "opens_at": q.opens_at, "closes_at": q.closes_at, "status": q.status, "open_now": taking.is_open(q)}
    if staff:
        out.update({"items": q.items, "pool": q.pool_id, "draw": q.draw, "shuffle": q.shuffle,
                    "created_at": q.created_at})
    return out


def _left(deadline: datetime | None) -> int | None:
    return max(0, int((deadline - now()).total_seconds())) if deadline else None


def attempt(a: e.Attempt, *, staff: bool = False) -> dict[str, Any]:
    out = {"id": a.id, "quiz": a.quiz_id, "number": a.number, "status": a.status, "started_at": a.started_at,
           "deadline": a.deadline, "seconds_left": _left(a.deadline) if a.status == e.GOING else None,
           "submitted_at": a.submitted_at, "ran_out": a.ran_out, "score": a.score, "possible": a.possible,
           "percent": a.percent, "passed": a.passed}
    if staff:
        who = identity.actors([a.person_id]).get(a.person_id)
        out.update({"person": a.person_id, "name": who.display_name if who else ""})
    return out


def taking_state(a: e.Attempt, saved: dict[Any, Any]) -> dict[str, Any]:
    """The attempt being answered: its questions as asked, and what has been saved."""
    items = []
    for x in a.questions:
        shown = questions.shown(x["question"], seed=a.id) or {}
        items.append({**shown, "points": x["points"], "answer": saved.get(shown.get("id"), {})})
    return {**attempt(a), "items": items, "answered": sum(1 for v in saved.values() if v)}
