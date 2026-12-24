"""Achievements for members (``member``): one's own XP, level, streak and badges, the badges there are, and the
place's leaderboard if it shows one."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, NotFound, query

from ..application.ports import store
from . import shapes

MEMBER = ["member"]
OWN = "achievements.mine"
PERMISSIONS = [OWN]


@dataclass
class Nothing:
    pass


@query("achievements.mine", permission=OWN, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    out = shapes.person(ctx, ctx.actor.id)
    got = {b["code"] for b in out["badges"]}
    out["to_earn"] = [{"code": b.code, "name": b.name, "description": b.description, "icon": b.icon}
                      for b in store().badges.of(ctx.container.id) if b.active and b.code not in got]
    return out


@dataclass
class Board:
    limit: int = 20


@query("achievements.board", permission=OWN, audiences=MEMBER)
def board(ctx: Context, data: Board) -> dict[str, Any]:
    if not ctx.settings("achievements.leaderboard") or not containers.is_member(
            ctx.actor.id, ctx.container.id, through_ancestors=True):
        raise NotFound(code="no_leaderboard")
    return {"items": shapes.board(ctx, max(1, min(data.limit, 100)))}


OPERATIONS = [mine, board]
