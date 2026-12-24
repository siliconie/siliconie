"""Making games: the questions (chosen, or drawn from a pool), the clock, lives and points; opening and closing."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.questions.interface import api as questions

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store

MAX_ITEMS = 200


def game(ctx: Context, key: UUID) -> e.Game:
    g = store().games.get(key)
    if g is None or g.container_id != ctx.container.id:
        raise Refused("no_such_game")
    return g


def _items(ctx: Context, value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise Rejected("items", "invalid")
    out: list[str] = []
    for raw in value:
        key = as_uuid(raw, "items")
        q = questions.question(key)
        if q is None or q["container"] != ctx.container.id or q["status"] != "active":
            raise Rejected("items", "no_such_question_here")
        if q["kind"] == "written":
            raise Rejected("items", "written_not_in_games")
        if str(key) not in out:
            out.append(str(key))
    return out


def set_game(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Game:
    g = (e.Game(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=now())
         if key is None else game(ctx, key))
    if key is None or "title" in given:
        g.title = rules.text(given.get("title"), "title", 120, needed=True)
    if "summary" in given:
        g.summary = rules.text(given["summary"], "summary", 1000)
    if "picture" in given:
        g.picture = rules.text(given["picture"], "picture", 500)
    if "items" in given:
        g.items = _items(ctx, given["items"])
    if "pool" in given:
        pool = as_uuid(given["pool"], "pool")
        if pool is not None:
            p = questions.pool(pool)
            if p is None or p["container"] != ctx.container.id:
                raise Rejected("pool", "no_such_pool_here")
        g.pool_id = pool
    for name, low, high in (("count", 1, 100), ("seconds", 0, 600), ("lives", 0, 10), ("points", 1, 1000),
                            ("plays", 0, 1000)):
        if name in given:
            setattr(g, name, rules.number(given[name], name, low, high))
    if "speed_bonus" in given:
        g.speed_bonus = bool(given["speed_bonus"])
    if key is None:
        store().games.add(g)
    else:
        store().games.save(g)
    ctx.changed("games.game", resource=g.id)
    return g


def set_status(ctx: Context, key: UUID, status: str) -> e.Game:
    g = game(ctx, key)
    if status == e.OPEN:
        if not g.items and g.pool_id is None:
            raise Refused("game_has_no_questions")
        g.opened_at = g.opened_at or now()
    g.status = status
    store().games.save(g)
    ctx.changed("games.game", resource=g.id)
    return g


def remove(ctx: Context, key: UUID) -> None:
    g = game(ctx, key)
    if store().runs.any_of(g.id):
        raise Refused("game_has_runs")
    store().games.remove(g.id)
    ctx.changed("games.game", resource=g.id)
