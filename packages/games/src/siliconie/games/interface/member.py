"""Playing (``member``): the games on offer, a run, answering the question in play, and the best scores."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import playing
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
PLAY = "games.play"
PERMISSIONS = [PLAY]


@dataclass
class Nothing:
    pass


@query("games.catalog", permission=PLAY, audiences=MEMBER)
def catalog(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [{**shapes.game(g), "played": store().runs.played(g.id, ctx.actor.id)}
                      for g in playing.catalog(ctx)]}


@dataclass
class One:
    id: UUID


@command("games.play", permission=PLAY, audiences=MEMBER)
def play(ctx: Context, data: One) -> dict[str, Any]:
    """Start a run of a game, or carry on the one in play."""
    with refusals():
        return shapes.run(playing.play(ctx, data.id))


@dataclass
class Answer:
    id: UUID  # the run
    question: UUID
    answer: Any = None


@command("games.answer", permission=PLAY, audiences=MEMBER)
def answer(ctx: Context, data: Answer) -> dict[str, Any]:
    with refusals():
        r, last = playing.answer(ctx, data.id, data.question, data.answer)
    return shapes.run(r, last=last)


@query("games.run", permission=PLAY, audiences=MEMBER)
def run(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.run(playing.mine(ctx, data.id))


@query("games.mine", permission=PLAY, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.run(r) for r in store().runs.of_person(ctx.container.id, ctx.actor.id)]}


@query("games.board", permission=PLAY, audiences=MEMBER)
def board(ctx: Context, data: One) -> dict[str, Any]:
    """Each player's best run of a game."""
    with refusals():
        g = playing._open(ctx, data.id)
    return {"items": shapes.board(playing.board(g))}


OPERATIONS = [catalog, play, answer, run, mine, board]
