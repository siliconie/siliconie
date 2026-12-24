"""Writing a quiz: its questions (chosen, or drawn from a pool), how it is taken, and when it is open."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.questions.interface import api as questions

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store

DEFAULT_FEEDBACK = {e.PRACTICE: e.AFTER_EACH, e.EXAM: e.AFTER_SUBMIT, e.SURVEY: e.NEVER}


def quiz(ctx: Context, key: UUID) -> e.Quiz:
    q = store().quizzes.get(key)
    if q is None or q.container_id != ctx.container.id:
        raise Refused("no_such_quiz")
    return q


def _text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def _items(ctx: Context, raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or len(raw) > 200:
        raise Rejected("items", "too_many_quiz_questions")
    out, seen = [], set()
    for x in raw:
        x = x if isinstance(x, dict) else {"question": x}
        qid = as_uuid(x.get("question"), "items")
        found = questions.question(qid) if qid else None
        if found is None or found["container"] != ctx.container.id or found["status"] != "active":
            raise Rejected("items", "no_such_question_here")
        if qid in seen:
            continue
        seen.add(qid)
        points = found["points"]
        if x.get("points") not in (None, ""):
            try:
                points = Decimal(str(x["points"]))
            except InvalidOperation:
                raise Rejected("items", "invalid") from None
            if not Decimal("0.25") <= points <= 1000:
                raise Rejected("items", "out_of_range")
        out.append({"question": str(qid), "points": str(points)})
    return out


def _fill(ctx: Context, q: e.Quiz, given: dict[str, Any], *, taken: bool) -> None:
    if "title" in given:
        q.title = _text(given["title"], "title", 120, needed=True)
    if "description" in given:
        q.description = _text(given["description"], "description", 4000)
    if taken and any(k in given for k in ("items", "pool", "draw", "mode")):
        raise Refused("quiz_has_attempts")
    if "mode" in given:
        if given["mode"] not in e.MODES:
            raise Rejected("mode", "invalid_quiz_mode")
        q.mode = given["mode"]
        if "feedback" not in given:
            q.feedback = DEFAULT_FEEDBACK[q.mode]
        if q.mode == e.PRACTICE and "tries" not in given:
            q.tries = 0
    if "items" in given:
        q.items = _items(ctx, given["items"])
    if "pool" in given:
        pool = questions.pool(given["pool"]) if given["pool"] else None
        if given["pool"] and (pool is None or pool["container"] != ctx.container.id):
            raise Rejected("pool", "no_such_pool_here")
        q.pool_id = pool["id"] if pool else None
    if "draw" in given:
        if not isinstance(given["draw"], int) or not 1 <= given["draw"] <= 200:
            raise Rejected("draw", "out_of_range")
        q.draw = given["draw"]
    if "shuffle" in given:
        q.shuffle = bool(given["shuffle"])
    if "minutes" in given:
        if given["minutes"] is not None and (not isinstance(given["minutes"], int) or not 1 <= given["minutes"] <= 600):
            raise Rejected("minutes", "out_of_range")
        q.minutes = given["minutes"] or None
    if "tries" in given:
        if not isinstance(given["tries"], int) or not 0 <= given["tries"] <= 100:
            raise Rejected("tries", "out_of_range")
        q.tries = given["tries"]
    if "pass_percent" in given:
        p = given["pass_percent"]
        if p is not None and not 0 < Decimal(str(p)) <= 100:
            raise Rejected("pass_percent", "out_of_range")
        q.pass_percent = Decimal(str(p)) if p is not None else None
    if "feedback" in given:
        if given["feedback"] not in e.FEEDBACK:
            raise Rejected("feedback", "invalid_feedback")
        q.feedback = given["feedback"]
    if "show_answers" in given:
        q.show_answers = bool(given["show_answers"])
    for side in ("opens_at", "closes_at"):
        if side in given:
            setattr(q, side, given[side] if isinstance(given[side], datetime) else None)
    if q.opens_at and q.closes_at and q.closes_at <= q.opens_at:
        raise Rejected("closes_at", "closes_before_opening")
    if q.items and q.pool_id:
        raise Rejected("pool", "questions_or_pool")
    if q.mode == e.SURVEY:
        q.feedback, q.pass_percent = e.NEVER, None


def create(ctx: Context, given: dict[str, Any]) -> e.Quiz:
    q = e.Quiz(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=now())
    _fill(ctx, q, {"mode": e.EXAM, **given}, taken=False)
    store().quizzes.add(q)
    return q


def change(ctx: Context, key: UUID, given: dict[str, Any]) -> e.Quiz:
    q = quiz(ctx, key)
    _fill(ctx, q, given, taken=bool(store().attempts.of_quiz(q.id)))
    store().quizzes.save(q)
    return q


def open_(ctx: Context, key: UUID) -> e.Quiz:
    q = quiz(ctx, key)
    if q.pool_id is None and not q.items:
        raise Refused("quiz_has_no_questions")
    if q.pool_id is not None and (questions.pool(q.pool_id) or {"size": 0})["size"] == 0:
        raise Refused("quiz_has_no_questions")
    q.status = e.OPEN
    store().quizzes.save(q)
    return q


def close(ctx: Context, key: UUID) -> e.Quiz:
    q = quiz(ctx, key)
    q.status = e.CLOSED
    store().quizzes.save(q)
    return q


def remove(ctx: Context, key: UUID) -> None:
    q = quiz(ctx, key)
    if store().attempts.of_quiz(q.id):
        raise Refused("quiz_has_attempts")
    store().quizzes.remove(q.id)
