"""Taking a quiz: start an attempt, answer as you go, submit (or run out of time), get marked, review."""
from __future__ import annotations

import random
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id
from siliconie.questions.interface import api as questions

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import Finished
from .ports import now, store

EXPIRE = "quizzes.attempt.expire"


def _quiz(ctx: Context, key: UUID) -> e.Quiz:
    q = store().quizzes.get(key)
    if q is None or q.container_id != ctx.container.id or q.status == e.DRAFT:
        raise Refused("no_such_quiz")
    return q


def is_open(q: e.Quiz) -> bool:
    at = now()
    return (q.status == e.OPEN and (q.opens_at is None or q.opens_at <= at)
            and (q.closes_at is None or at < q.closes_at))


def start(ctx: Context, key: UUID) -> e.Attempt:
    q = _quiz(ctx, key)
    if not containers.is_member(ctx.actor.id, q.container_id, through_ancestors=True):
        raise Refused("no_such_quiz")
    mine = store().attempts.of_person(q.id, ctx.actor.id)
    going = next((a for a in mine if a.status == e.GOING), None)
    if going is not None:
        return attempt_now(going)
    if not is_open(q):
        raise Refused("quiz_not_open")
    if q.tries and len(mine) >= q.tries:
        raise Refused("no_tries_left")
    a = e.Attempt(id=new_id(), quiz_id=q.id, container_id=q.container_id, person_id=ctx.actor.id,
                  number=len(mine) + 1, started_at=now())
    if q.pool_id is not None:
        drawn = questions.draw(q.pool_id, q.draw, seed=str(a.id))
        a.questions = [{"question": str(x), "points": str(questions.question(x)["points"])} for x in drawn]
    else:
        a.questions = [dict(x) for x in q.items]
        if q.shuffle:
            random.Random(str(a.id)).shuffle(a.questions)
    if not a.questions:
        raise Refused("quiz_has_no_questions")
    a.possible = sum((Decimal(x["points"]) for x in a.questions), Decimal(0))
    if q.minutes:
        a.deadline = a.started_at + timedelta(minutes=q.minutes)
    if q.closes_at and (a.deadline is None or q.closes_at < a.deadline):
        a.deadline = q.closes_at
    store().attempts.add(a)
    if a.deadline is not None:
        jobs.schedule(EXPIRE, {"id": str(a.id)}, container=a.container_id, at=a.deadline,
                      key=f"quizzes:expire:{a.id}")
    return a


def attempt_now(a: e.Attempt) -> e.Attempt:
    """An attempt as it stands; one whose time is up is submitted first."""
    if a.status == e.GOING and a.deadline is not None and now() >= a.deadline:
        _submit(a, ran_out=True)
    return a


def mine(ctx: Context, key: UUID) -> e.Attempt:
    a = store().attempts.get(key)
    if a is None or a.person_id != ctx.actor.id or a.container_id != ctx.container.id:
        raise Refused("no_such_attempt")
    return attempt_now(a)


def answer(ctx: Context, key: UUID, question: UUID, value: Any) -> dict[str, Any]:
    a = mine(ctx, key)
    if a.status != e.GOING:
        raise Refused("attempt_submitted")
    item = next((x for x in a.questions if x["question"] == str(question)), None)
    if item is None:
        raise Rejected("question", "not_in_this_attempt")
    q = store().quizzes.get(a.quiz_id)
    value = value if isinstance(value, dict) else {}
    if q.mode == e.SURVEY:
        got = {"answered": any(v not in (None, "", [], {}) for v in value.values()), "correct": None, "points": None,
               "needs_marking": False}
    else:
        got = questions.check(question, value, Decimal(item["points"]))
    r = store().responses.find(a.id, question)
    if r is None:
        r = e.Response(id=new_id(), attempt_id=a.id, question_id=question)
        _set(r, value, got)
        store().responses.add(r)
    else:
        _set(r, value, got)
        store().responses.save(r)
    out: dict[str, Any] = {"question": question, "saved": True}
    if q.feedback == e.AFTER_EACH and q.mode != e.SURVEY:
        out.update({"correct": got["correct"], "points": got["points"], "needs_marking": got["needs_marking"]})
        if q.show_answers and got["correct"] is False:
            out.update(questions.explanation(question) or {})
    return out


def _set(r: e.Response, value: dict[str, Any], got: dict[str, Any]) -> None:
    r.value, r.answered, r.correct = value, got["answered"], got["correct"]
    r.points, r.needs_marking, r.at = got["points"], got["needs_marking"], now()


def submit(ctx: Context, key: UUID) -> e.Attempt:
    a = mine(ctx, key)
    if a.status == e.GOING:
        _submit(a, ran_out=False)
    return a


def _submit(a: e.Attempt, *, ran_out: bool) -> None:
    have = {r.question_id for r in store().responses.of(a.id)}
    for x in a.questions:
        qid = UUID(x["question"])
        if qid not in have:
            store().responses.add(e.Response(id=new_id(), attempt_id=a.id, question_id=qid, points=Decimal(0),
                                             correct=False, at=now()))
    a.status, a.submitted_at, a.ran_out = e.SUBMITTED, now(), ran_out
    store().attempts.save(a)
    _finish_if_marked(a)


def _finish_if_marked(a: e.Attempt) -> None:
    found = store().responses.of(a.id)
    if any(r.needs_marking for r in found):
        return
    q = store().quizzes.get(a.quiz_id)
    if q.mode == e.SURVEY:
        a.score = a.percent = a.passed = None
    else:
        a.score = sum((r.points or Decimal(0) for r in found), Decimal(0))
        a.percent = (a.score * 100 / a.possible).quantize(Decimal("0.1")) if a.possible else Decimal(0)
        a.passed = a.percent >= q.pass_percent if q.pass_percent is not None else None
    a.status = e.MARKED
    store().attempts.save(a)
    from siliconie.kernel.isolation import system_context

    with system_context(a.container_id) as ctx:
        ctx.emit(Finished(attempt=a.id, quiz=a.quiz_id, container=a.container_id, person=a.person_id,
                          percent=str(a.percent) if a.percent is not None else None, passed=a.passed))


def expire_due(ctx: Context, key: UUID) -> str:
    a = store().attempts.get(key)
    if a is None or a.status != e.GOING:
        return "nothing"
    if a.deadline is not None and now() < a.deadline:
        return "not_yet"
    _submit(a, ran_out=True)
    return "submitted"


def mark(ctx: Context, attempt: UUID, question: UUID, points: Any, comment: str) -> e.Attempt:
    """Staff mark a written answer, or change any answer's points."""
    a = store().attempts.get(attempt)
    if a is None or a.container_id != ctx.container.id:
        raise Refused("no_such_attempt")
    if a.status == e.GOING:
        raise Refused("attempt_not_submitted")
    item = next((x for x in a.questions if x["question"] == str(question)), None)
    r = store().responses.find(a.id, question)
    if item is None or r is None:
        raise Rejected("question", "not_in_this_attempt")
    try:
        got = Decimal(str(points))
    except Exception:  # noqa: BLE001
        raise Rejected("points", "invalid") from None
    if not 0 <= got <= Decimal(item["points"]):
        raise Rejected("points", "out_of_range")
    r.points, r.needs_marking, r.marked_by = got.quantize(Decimal("0.01")), False, ctx.actor.id
    r.correct = got == Decimal(item["points"])
    r.comment = str(comment or "").strip()[:1000]
    store().responses.save(r)
    if a.status == e.MARKED:
        a.status = e.SUBMITTED
    _finish_if_marked(a)
    return a


def review(a: e.Attempt, *, staff: bool = False) -> list[dict[str, Any]]:
    q = store().quizzes.get(a.quiz_id)
    got = {r.question_id: r for r in store().responses.of(a.id)}
    out = []
    for x in a.questions:
        qid = UUID(x["question"])
        r = got.get(qid)
        row: dict[str, Any] = {"question": questions.shown(qid), "points_possible": Decimal(x["points"]),
                               "answer": r.value if r else {}, "answered": bool(r and r.answered)}
        if a.status != e.GOING and (staff or q.feedback != e.NEVER) and q.mode != e.SURVEY:
            row.update({"correct": r.correct if r else False, "points": r.points if r else Decimal(0),
                        "needs_marking": bool(r and r.needs_marking), "comment": r.comment if r else ""})
            if staff or q.show_answers:
                row.update(questions.explanation(qid) or {})
        out.append(row)
    return out
