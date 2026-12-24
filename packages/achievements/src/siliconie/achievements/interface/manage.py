"""Achievements, for the people who run a place (``manage``): badges and their rules, giving XP or a badge by
hand, and seeing anyone's progress."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, new_id, query

from ..application import earning
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "achievements.read", "achievements.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Nothing:
    pass


@query("achievements.badge.list", permission=READ, audiences=MANAGE)
def badge_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.badge(b) for b in store().badges.of(ctx.container.id)]}


@dataclass
class BadgeSet:
    id: UUID | None = None  # none: a new badge
    code: str | None = None
    name: str | None = None
    description: str | None = None
    icon: str | None = None
    rule: str | None = None  # manual; xp, level, streak (at least value); count (value awards for reason)
    value: int | None = None
    reason: str | None = None  # for count: what is counted, e.g. quiz.passed
    active: bool | None = None


@command("achievements.badge.set", permission=WRITE, audiences=MANAGE)
def badge_set(ctx: Context, data: BadgeSet) -> dict[str, Any]:
    with refusals():
        return shapes.badge(earning.set_badge(ctx, data.id, given_of(data)))


@dataclass
class One:
    id: UUID


@command("achievements.badge.remove", permission=WRITE, audiences=MANAGE)
def badge_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Remove a badge nobody has earned; turn others off instead."""
    with refusals():
        earning.remove_badge(ctx, data.id)
    return {"removed": True}


@dataclass
class Grant:
    person: UUID
    code: str
    note: str = ""


@command("achievements.grant", permission=WRITE, audiences=MANAGE)
def grant(ctx: Context, data: Grant) -> dict[str, Any]:
    with refusals():
        earning.grant(ctx, data.person, data.code, data.note)
    return shapes.person(ctx, data.person)


@dataclass
class Revoke:
    person: UUID
    code: str


@command("achievements.revoke", permission=WRITE, audiences=MANAGE)
def revoke(ctx: Context, data: Revoke) -> dict[str, Any]:
    with refusals():
        earning.revoke(ctx, data.person, data.code)
    return shapes.person(ctx, data.person)


@dataclass
class Give:
    person: UUID
    xp: int  # may be below zero to take some back
    reason: str = "given"


@command("achievements.give", permission=WRITE, audiences=MANAGE)
def give(ctx: Context, data: Give) -> dict[str, Any]:
    with refusals():
        return earning.award(ctx, data.person, data.xp, data.reason, f"given:{new_id()}", by=ctx.actor.id)


@dataclass
class Person:
    person: UUID


@query("achievements.person", permission=READ, audiences=MANAGE)
def person(ctx: Context, data: Person) -> dict[str, Any]:
    return shapes.person(ctx, data.person)


@dataclass
class Board:
    limit: int = 20


@query("achievements.leaderboard", permission=READ, audiences=MANAGE)
def leaderboard(ctx: Context, data: Board) -> dict[str, Any]:
    return {"items": shapes.board(ctx, max(1, min(data.limit, 200)))}


OPERATIONS = [badge_list, badge_set, badge_remove, grant, revoke, give, person, leaderboard]
