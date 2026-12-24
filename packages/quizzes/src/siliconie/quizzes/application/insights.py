"""How a quiz went: attempts, scores, pass rate, time taken, the hardest questions, and each person's best."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.questions.interface import api as questions

from ..domain import entities as e
from .ports import store


def of(q: e.Quiz) -> dict[str, Any]:
    tries = store().attempts.of_quiz(q.id)
    done = [a for a in tries if a.status == e.MARKED]
    scored = [a.percent for a in done if a.percent is not None]
    minutes = [(a.submitted_at - a.started_at).total_seconds() / 60 for a in done if a.submitted_at and a.started_at]
    passed = [a for a in done if a.passed is not None]
    best: dict[UUID, e.Attempt] = {}
    for a in done:
        b = best.get(a.person_id)
        if b is None or (a.percent or 0) > (b.percent or 0):
            best[a.person_id] = a
    names = identity.actors(list(best))
    board = sorted(best.values(), key=lambda a: (-(a.percent or 0), a.submitted_at))
    responses = store().responses.of_attempts([a.id for a in tries if a.status != e.GOING])
    per: dict[UUID, list[e.Response]] = {}
    for r in responses:
        per.setdefault(r.question_id, []).append(r)
    hardest = []
    for qid, rs in per.items():
        marked = [r for r in rs if r.correct is not None]
        right = sum(1 for r in marked if r.correct)
        shown = questions.shown(qid) or {"prompt": ""}
        hardest.append({"question": qid, "prompt": shown["prompt"][:200], "asked": len(rs),
                        "answered": sum(1 for r in rs if r.answered),
                        "right_percent": (Decimal(right * 100) / len(marked)).quantize(Decimal("0.1")) if marked
                        else None})
    hardest.sort(key=lambda x: (x["right_percent"] is None, x["right_percent"] or 0))
    return {
        "attempts": len(tries), "people": len({a.person_id for a in tries}), "finished": len(done),
        "waiting_for_marking": sum(1 for a in tries if a.status == e.SUBMITTED),
        "average_percent": (sum(scored, Decimal(0)) / len(scored)).quantize(Decimal("0.1")) if scored else None,
        "pass_rate": (Decimal(sum(1 for a in passed if a.passed) * 100) / len(passed)).quantize(Decimal("0.1"))
        if passed else None,
        "average_minutes": round(sum(minutes) / len(minutes), 1) if minutes else None,
        "ran_out": sum(1 for a in done if a.ran_out),
        "hardest": hardest[:20],
        "best": [{"person": a.person_id, "name": names[a.person_id].display_name if a.person_id in names else "",
                  "percent": a.percent, "attempt": a.id} for a in board[:50]],
    }
