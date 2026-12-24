"""Taking quizzes (``member``): the open quizzes, an attempt answered as you go, submitting, and the review."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, command, query

from ..application import taking
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
TAKE = "quizzes.take"
PERMISSIONS = [TAKE]


@dataclass
class Nothing:
    pass


@query("quizzes.open", permission=TAKE, audiences=MEMBER)
def open_quizzes(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The quizzes one may take here now, with one's tries."""
    if not containers.is_member(ctx.actor.id, ctx.container.id, through_ancestors=True):
        return {"items": []}
    out = []
    for q in store().quizzes.of(ctx.container.id, status=e.OPEN):
        if not taking.is_open(q):
            continue
        mine = store().attempts.of_person(q.id, ctx.actor.id)
        out.append({**shapes.quiz(q, staff=False), "tries_used": len(mine),
                    "best_percent": max((a.percent for a in mine if a.percent is not None), default=None)})
    return {"items": out}


@dataclass
class One:
    id: UUID


@command("quizzes.start", permission=TAKE, audiences=MEMBER)
def start(ctx: Context, data: One) -> dict[str, Any]:
    """Start an attempt (or go back to the one under way)."""
    with refusals():
        a = taking.start(ctx, data.id)
    return state_of(a)


def state_of(a: e.Attempt) -> dict[str, Any]:
    saved = {r.question_id: r.value for r in store().responses.of(a.id)}
    return shapes.taking_state(a, saved)


@query("quizzes.attempt", permission=TAKE, audiences=MEMBER)
def attempt(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return state_of(taking.mine(ctx, data.id))


@dataclass
class Answer:
    id: UUID  # the attempt
    question: UUID
    answer: dict[str, Any] = field(default_factory=dict)  # {choice} {choices} {answer} {text} {number} {order}...


@command("quizzes.answer", permission=TAKE, audiences=MEMBER)
def answer(ctx: Context, data: Answer) -> dict[str, Any]:
    """Save an answer; in a practice quiz, hear at once whether it was right."""
    with refusals():
        return taking.answer(ctx, data.id, data.question, data.answer)


@command("quizzes.submit", permission=TAKE, audiences=MEMBER)
def submit(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        a = taking.submit(ctx, data.id)
    return shapes.attempt(a)


@query("quizzes.review", permission=TAKE, audiences=MEMBER)
def review(ctx: Context, data: One) -> dict[str, Any]:
    """A submitted attempt: each question, one's answer, and as the quiz allows, the marks and right answers."""
    with refusals():
        a = taking.mine(ctx, data.id)
        if a.status == e.GOING:
            from ..domain.errors import Refused

            raise Refused("attempt_not_submitted")
    return {**shapes.attempt(a), "items": taking.review(a)}


@query("quizzes.mine", permission=TAKE, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    found = store().attempts.of_person_here(ctx.container.id, ctx.actor.id)
    titles = {q.id: q.title for q in store().quizzes.of(ctx.container.id)}
    return {"items": [{**shapes.attempt(taking.attempt_now(a)), "title": titles.get(a.quiz_id, "")} for a in found]}


OPERATIONS = [open_quizzes, start, attempt, answer, submit, review, mine]
