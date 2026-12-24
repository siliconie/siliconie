"""The question bank, for the people who run a place (``manage``): write questions and pools, try an answer, and
see what a pool would draw."""
from __future__ import annotations

from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import bank
from ..application.ports import refusals, store
from ..domain import rules
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "questions.read", "questions.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Listing:
    q: str = ""
    kind: str = ""
    tag: str = ""
    difficulty: int | None = None
    status: str = "active"  # active, archived, or "" for both
    limit: int = 50
    offset: int = 0


@query("questions.question.list", permission=READ, audiences=MANAGE)
def question_list(ctx: Context, data: Listing) -> dict[str, Any]:
    found, total = store().questions.of(ctx.container.id, q=data.q.strip(), kind=data.kind, tag=data.tag,
                                        difficulty=data.difficulty, status=data.status,
                                        limit=max(1, min(data.limit, 200)), offset=max(0, data.offset))
    return {"items": [shapes.brief(q) for q in found], "total": total}


@dataclass
class One:
    id: UUID


@query("questions.question.show", permission=READ, audiences=MANAGE)
def question_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.question(bank.question(ctx, data.id))


@dataclass
class Details:
    prompt: str | None = None
    options: list[Any] | None = None  # [{id, label}] (match: also side "left" or "right"); plain labels get a, b, c
    key: dict[str, Any] | None = None  # by kind: single {answer}, multiple {answers, partial}, true_false {answer},
    # short {accept, case, punctuation}, number {answer, tolerance}, order {order, partial},
    # match {pairs: {left: right}, partial}, written {guide}
    points: Decimal | None = None
    difficulty: int | None = None  # 1 easy .. 5 hard
    tags: list[str] | None = None
    explanation: str | None = None
    media: dict[str, Any] | None = None  # {image, audio, alt}


@dataclass(kw_only=True)
class Create(Details):
    kind: str  # single, multiple, true_false, short, number, order, match, written


@command("questions.question.create", permission=WRITE, audiences=MANAGE)
def question_create(ctx: Context, data: Create) -> dict[str, Any]:
    with refusals():
        return shapes.question(bank.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class Update(Details):
    id: UUID
    kind: str | None = None


@command("questions.question.update", permission=WRITE, audiences=MANAGE)
def question_update(ctx: Context, data: Update) -> dict[str, Any]:
    with refusals():
        return shapes.question(bank.change(ctx, data.id, given_of(data)))


@command("questions.question.archive", permission=WRITE, audiences=MANAGE)
def question_archive(ctx: Context, data: One) -> dict[str, Any]:
    """Stop drawing a question; quizzes that already have it keep it."""
    with refusals():
        return shapes.question(bank.archive(ctx, data.id))


@command("questions.question.restore", permission=WRITE, audiences=MANAGE)
def question_restore(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.question(bank.archive(ctx, data.id, restore=True))


@command("questions.question.remove", permission=WRITE, audiences=MANAGE)
def question_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        bank.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Try:
    id: UUID
    response: dict[str, Any]  # {choice} {choices} {answer} {text} {number} {order} {pairs}


@query("questions.question.try", permission=READ, audiences=MANAGE)
def question_try(ctx: Context, data: Try) -> dict[str, Any]:
    """Mark an answer, to check a question's key while writing it."""
    with refusals():
        return rules.check(bank.question(ctx, data.id), data.response)


@dataclass
class Nothing:
    pass


@query("questions.pool.list", permission=READ, audiences=MANAGE)
def pool_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.pool(p) for p in store().pools.of(ctx.container.id)]}


@dataclass
class PoolSet:
    id: UUID | None = None  # none: a new pool
    name: str | None = None
    description: str | None = None
    questions: list[UUID] | None = None  # chosen questions; or leave empty and filter by tags, kinds, difficulty
    tags: list[str] | None = None
    kinds: list[str] | None = None
    lowest: int | None = None
    highest: int | None = None
    everything: bool | None = None  # a pool of every active question


@command("questions.pool.set", permission=WRITE, audiences=MANAGE)
def pool_set(ctx: Context, data: PoolSet) -> dict[str, Any]:
    with refusals():
        return shapes.pool(bank.set_pool(ctx, data.id, given_of(data)))


@command("questions.pool.remove", permission=WRITE, audiences=MANAGE)
def pool_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        bank.remove_pool(ctx, data.id)
    return {"removed": True}


@dataclass
class Draw:
    id: UUID
    count: int = 10
    spread: bool = True  # take from each difficulty in turn


@query("questions.pool.draw", permission=READ, audiences=MANAGE)
def pool_draw(ctx: Context, data: Draw) -> dict[str, Any]:
    """What a draw from the pool could give, to see that it holds enough."""
    with refusals():
        p = bank.pool(ctx, data.id)
    found = bank.in_pool(p)
    return {"size": len(found), "items": [shapes.brief(q) for q in rules.draw(found, max(1, min(data.count, 100)),
                                                                              spread=data.spread)]}


OPERATIONS = [question_list, question_show, question_create, question_update, question_archive, question_restore,
              question_remove, question_try, pool_list, pool_set, pool_remove, pool_draw]
