"""Quizzes, for the people who run a place (``manage``): write and open quizzes, see attempts, mark written
answers, and see how a quiz went."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, command, query

from ..application import authoring, insights, taking
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE, MARK = "quizzes.read", "quizzes.manage", "quizzes.mark"
PERMISSIONS = [READ, WRITE, MARK]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Listing:
    status: str = ""  # draft, open, closed


@query("quizzes.quiz.list", permission=READ, audiences=MANAGE)
def quiz_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.quiz(q) for q in store().quizzes.of(ctx.container.id, status=data.status)]}


@dataclass
class One:
    id: UUID


@query("quizzes.quiz.show", permission=READ, audiences=MANAGE)
def quiz_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.quiz(authoring.quiz(ctx, data.id))


@dataclass
class Details:
    description: str | None = None
    mode: str | None = None  # practice (feedback as you go, any tries), exam, survey (not marked)
    items: list[Any] | None = None  # chosen questions: [{question, points}] or ids
    pool: UUID | None = None  # or draw from a pool
    draw: int | None = None  # how many to draw
    shuffle: bool | None = None
    minutes: int | None = None
    tries: int | None = None  # 0 for any
    pass_percent: Decimal | None = None
    feedback: str | None = None  # after_each, after_submit, never
    show_answers: bool | None = None
    opens_at: datetime | None = None
    closes_at: datetime | None = None


@dataclass(kw_only=True)
class Create(Details):
    title: str


@command("quizzes.quiz.create", permission=WRITE, audiences=MANAGE)
def quiz_create(ctx: Context, data: Create) -> dict[str, Any]:
    with refusals():
        return shapes.quiz(authoring.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class Update(Details):
    id: UUID
    title: str | None = None


@command("quizzes.quiz.update", permission=WRITE, audiences=MANAGE)
def quiz_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change a quiz. Its questions and mode can't change once someone has made an attempt."""
    with refusals():
        return shapes.quiz(authoring.change(ctx, data.id, given_of(data)))


@command("quizzes.quiz.open", permission=WRITE, audiences=MANAGE)
def quiz_open(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.quiz(authoring.open_(ctx, data.id))


@command("quizzes.quiz.close", permission=WRITE, audiences=MANAGE)
def quiz_close(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.quiz(authoring.close(ctx, data.id))


@command("quizzes.quiz.remove", permission=WRITE, audiences=MANAGE)
def quiz_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        authoring.remove(ctx, data.id)
    return {"removed": True}


@query("quizzes.quiz.insights", permission=READ, audiences=MANAGE)
def quiz_insights(ctx: Context, data: One) -> dict[str, Any]:
    """Attempts, average score, pass rate, time taken, the hardest questions and each person's best."""
    with refusals():
        return insights.of(authoring.quiz(ctx, data.id))


@query("quizzes.attempt.list", permission=READ, audiences=MANAGE)
def attempt_list(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        q = authoring.quiz(ctx, data.id)
    return {"items": [shapes.attempt(taking.attempt_now(a), staff=True) for a in store().attempts.of_quiz(q.id)]}


@query("quizzes.attempt.show", permission=READ, audiences=MANAGE)
def attempt_show(ctx: Context, data: One) -> dict[str, Any]:
    a = store().attempts.get(data.id)
    if a is None or a.container_id != ctx.container.id:
        raise NotFound(code="no_such_attempt")
    return {**shapes.attempt(taking.attempt_now(a), staff=True), "items": taking.review(a, staff=True)}


@query("quizzes.waiting", permission=MARK, audiences=MANAGE)
def waiting(ctx: Context, data: One) -> dict[str, Any]:
    """A quiz's written answers still to mark."""
    with refusals():
        q = authoring.quiz(ctx, data.id)
    from siliconie.questions.interface import api as questions

    return {"items": [{"attempt": r.attempt_id, "question": questions.shown(r.question_id), "answer": r.value,
                       "at": r.at} for r in store().responses.waiting(q.id)]}


@dataclass
class Mark:
    attempt: UUID
    question: UUID
    points: Decimal
    comment: str = ""


@command("quizzes.response.mark", permission=MARK, audiences=MANAGE)
def response_mark(ctx: Context, data: Mark) -> dict[str, Any]:
    """Mark a written answer, or change an answer's points; the attempt is finished once all are marked."""
    with refusals():
        return shapes.attempt(taking.mark(ctx, data.attempt, data.question, data.points, data.comment), staff=True)


OPERATIONS = [quiz_list, quiz_show, quiz_create, quiz_update, quiz_open, quiz_close, quiz_remove, quiz_insights,
              attempt_list, attempt_show, waiting, response_mark]
