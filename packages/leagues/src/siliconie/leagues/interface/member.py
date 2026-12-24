"""Taking part (``member``): the leagues on offer, a league's table and matches, entering and leaving."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, command, query

from ..application import entering
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
TAKE_PART = "leagues.take_part"
PERMISSIONS = [TAKE_PART]


@dataclass
class Nothing:
    pass


@query("leagues.list", permission=TAKE_PART, audiences=MEMBER)
def listing(ctx: Context, data: Nothing) -> dict[str, Any]:
    if not containers.is_member(ctx.actor.id, ctx.container.id, through_ancestors=True):
        return {"items": []}
    return {"items": [shapes.league(lg) for lg in store().leagues.of(ctx.container.id)
                      if lg.status in (e.OPEN, e.SETTLED)]}


@dataclass
class One:
    id: UUID


@query("leagues.show", permission=TAKE_PART, audiences=MEMBER)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A league: its table, its matches, and one's own entry."""
    with refusals():
        return shapes.full(entering.open_to(ctx, data.id), me=ctx.actor.id)


@dataclass
class Enter:
    id: UUID
    name: str | None = None  # the team's or player's name in the table
    account: str | None = None  # for a paid league: the number or card holder paying
    method: str | None = None
    network: str | None = None
    payer: dict[str, str] | None = None
    return_url: str | None = None


@command("leagues.enter", permission=TAKE_PART, audiences=MEMBER)
def enter(ctx: Context, data: Enter) -> dict[str, Any]:
    with refusals():
        x, next_url = entering.enter(ctx, data.id, data.name, {
            "account": data.account, "method": data.method, "network": data.network, "payer": data.payer,
            "return_url": data.return_url})
    return {**shapes.entry(x), "next_url": next_url}


@command("leagues.leave", permission=TAKE_PART, audiences=MEMBER)
def leave(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.entry(entering.leave(ctx, data.id))


@query("leagues.mine", permission=TAKE_PART, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    out = []
    for x in store().entries.of_person(ctx.container.id, ctx.actor.id):
        lg = store().leagues.get(x.league_id)
        out.append({**shapes.entry(x), "title": lg.title, "league_status": lg.status})
    return {"items": out}


OPERATIONS = [listing, show, enter, leave, mine]
