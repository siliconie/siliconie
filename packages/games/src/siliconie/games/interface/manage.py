"""Games, for the people who run a place (``manage``): make games from the question bank, open and close them, and
see the runs played."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, command, query

from ..application import building, playing
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "games.read", "games.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Listing:
    status: str = ""


@query("games.game.list", permission=READ, audiences=MANAGE)
def game_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.game(g, staff=True) for g in store().games.of(ctx.container.id, status=data.status)]}


@dataclass
class One:
    id: UUID


@query("games.game.show", permission=READ, audiences=MANAGE)
def game_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        g = building.game(ctx, data.id)
    return {**shapes.game(g, staff=True), "board": shapes.board(playing.board(g))}


@dataclass
class GameSet:
    id: UUID | None = None  # none: a new game
    title: str | None = None
    summary: str | None = None
    picture: str | None = None
    items: list[UUID] | None = None  # chosen questions, or ...
    pool: UUID | None = None  # ... a pool to draw from
    count: int | None = None
    seconds: int | None = None  # for each question; 0: no clock
    lives: int | None = None  # 0: no lives, play to the end
    points: int | None = None
    speed_bonus: bool | None = None
    plays: int | None = None  # runs each person may play; 0: any


@command("games.game.set", permission=WRITE, audiences=MANAGE)
def game_set(ctx: Context, data: GameSet) -> dict[str, Any]:
    with refusals():
        return shapes.game(building.set_game(ctx, data.id, given_of(data)), staff=True)


@command("games.game.open", permission=WRITE, audiences=MANAGE)
def game_open(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.game(building.set_status(ctx, data.id, e.OPEN), staff=True)


@command("games.game.close", permission=WRITE, audiences=MANAGE)
def game_close(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.game(building.set_status(ctx, data.id, e.CLOSED), staff=True)


@command("games.game.remove", permission=WRITE, audiences=MANAGE)
def game_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        building.remove(ctx, data.id)
    return {"removed": True}


@query("games.runs", permission=READ, audiences=MANAGE)
def runs(ctx: Context, data: One) -> dict[str, Any]:
    """Every run of a game, newest first."""
    with refusals():
        g = building.game(ctx, data.id)
    found = store().runs.of_game(g.id)[:200]
    names = identity.actors([r.person_id for r in found])
    return {"items": [{**shapes.run(r), "name": names[r.person_id].display_name if r.person_id in names else "",
                       "answers": r.answers} for r in found]}


OPERATIONS = [game_list, game_show, game_set, game_open, game_close, game_remove, runs]
