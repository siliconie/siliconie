"""A member's own skills in a place (``member``): the catalogue to choose from, saying what they hold, and how they
fit what a target needs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import catalogue
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
OWN = "skills.own"
PERMISSIONS = [OWN]


@query("skills.catalogue.list", permission=OWN, audiences=MEMBER)
def catalogue_list(ctx: Context) -> dict[str, Any]:
    return {"items": [shapes.skill(s) for s in store().skills.of(ctx.container.id)]}


@query("skills.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context) -> dict[str, Any]:
    return {"items": shapes.held(store().holdings.of_person(ctx.container.id, ctx.actor.id))}


@dataclass
class Mine:
    skill: UUID
    level: int
    since: date | None = None
    evidence: str | None = None


@command("skills.mine.set", permission=OWN, audiences=MEMBER)
def mine_set(ctx: Context, data: Mine) -> dict[str, Any]:
    """Say you hold a skill at a level. Changing the level of one staff confirmed waits for them to confirm it
    again."""
    given = {k: v for k, v in vars(data).items() if v is not None}
    with refusals():
        return shapes.held([catalogue.hold(ctx, ctx.actor.id, given, verify=False)])[0]


@dataclass
class One:
    id: UUID


@command("skills.mine.remove", permission=OWN, audiences=MEMBER)
def mine_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        catalogue.drop(ctx, data.id, own=True)
    return {"removed": True}


@dataclass
class Target:
    target_type: str
    target_id: str


@query("skills.mine.fit", permission=OWN, audiences=MEMBER)
def mine_fit(ctx: Context, data: Target) -> dict[str, Any]:
    """How your skills meet what a target here needs, such as a position you hold or want."""
    with refusals():
        kind, key, title = catalogue.target(ctx, data.target_type, data.target_id)
    return {"title": title, **shapes.fit(store().needs.of(kind, key),
                                         catalogue.levels_of(ctx.container.id, ctx.actor.id))}


OPERATIONS = [catalogue_list, mine_list, mine_set, mine_remove, mine_fit]
