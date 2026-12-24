"""Leagues, for the people who run a place (``manage``): set up leagues, add and remove entrants, record matches,
settle a league with its places and prizes, or call it off."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import entering, matching, running
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "leagues.read", "leagues.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Listing:
    status: str = ""


@query("leagues.league.list", permission=READ, audiences=MANAGE)
def league_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [shapes.league(lg) for lg in store().leagues.of(ctx.container.id, status=data.status)]}


@dataclass
class One:
    id: UUID


@query("leagues.league.show", permission=READ, audiences=MANAGE)
def league_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.full(running.league(ctx, data.id), staff=True)


@dataclass
class LeagueSet:
    id: UUID | None = None  # none: a new league
    title: str | None = None
    summary: str | None = None
    kind: str | None = None  # game, or matches
    game: UUID | None = None  # for a game league
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    max_entrants: int | None = None  # 0: any
    fee: Decimal | None = None  # 0: free
    currency: str | None = None
    prizes: list[dict[str, Any]] | None = None  # [{place, title, xp}]
    win_points: int | None = None
    draw_points: int | None = None


@command("leagues.league.set", permission=WRITE, audiences=MANAGE)
def league_set(ctx: Context, data: LeagueSet) -> dict[str, Any]:
    with refusals():
        return shapes.league(running.set_league(ctx, data.id, given_of(data)))


@command("leagues.league.open", permission=WRITE, audiences=MANAGE)
def league_open(ctx: Context, data: One) -> dict[str, Any]:
    """Open a league for entries."""
    with refusals():
        return shapes.league(running.open_league(ctx, data.id))


@command("leagues.league.settle", permission=WRITE, audiences=MANAGE)
def league_settle(ctx: Context, data: One) -> dict[str, Any]:
    """Once a league has ended: fix the places and give the prizes. Entrants are told."""
    with refusals():
        return shapes.full(running.settle(ctx, data.id), staff=True)


@command("leagues.league.cancel", permission=WRITE, audiences=MANAGE)
def league_cancel(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.league(running.cancel(ctx, data.id))


@command("leagues.league.remove", permission=WRITE, audiences=MANAGE)
def league_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        running.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Add:
    league: UUID
    person: UUID
    name: str | None = None  # the team's or player's name in the table


@command("leagues.entry.add", permission=WRITE, audiences=MANAGE)
def entry_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Add a member as an entrant, free of charge."""
    with refusals():
        return shapes.entry(entering.add(ctx, data.league, data.person, data.name), staff=True)


@dataclass
class Remove:
    id: UUID
    refund: bool = True


@command("leagues.entry.remove", permission=WRITE, audiences=MANAGE)
def entry_remove(ctx: Context, data: Remove) -> dict[str, Any]:
    with refusals():
        return shapes.entry(entering.withdraw(ctx, data.id, refund=data.refund), staff=True)


@dataclass
class MatchSet:
    id: UUID | None = None  # none: a new match
    league: UUID | None = None  # for a new match
    home: UUID | None = None  # entries
    away: UUID | None = None
    round: int | None = None
    at: datetime | None = None
    home_score: int | None = None  # both scores: played
    away_score: int | None = None
    cancelled: bool | None = None


@command("leagues.match.set", permission=WRITE, audiences=MANAGE)
def match_set(ctx: Context, data: MatchSet) -> dict[str, Any]:
    with refusals():
        mt = matching.set_match(ctx, data.id, given_of(data))
        return shapes.full(running.league(ctx, mt.league_id), staff=True)


@command("leagues.match.remove", permission=WRITE, audiences=MANAGE)
def match_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        matching.remove(ctx, data.id)
    return {"removed": True}


OPERATIONS = [league_list, league_show, league_set, league_open, league_settle, league_cancel, league_remove,
              entry_add, entry_remove, match_set, match_remove]
