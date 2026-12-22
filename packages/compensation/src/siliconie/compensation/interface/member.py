"""A member's own pay and benefits (``member``); and as a manager, proposing pay for their team, without seeing it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import benefits, pay
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes
from .manage import Dependants, End, One, Propose, given_of

MEMBER = ["member"]
OWN = "compensation.own"
PERMISSIONS = [OWN]


@query("compensation.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context) -> dict[str, Any]:
    """What you are paid here today, every line you had, your benefits, and plans you may join yourself."""
    out = shapes.person(ctx.container.id, ctx.actor.id, history=False)
    out["history"] = [shapes.line(x) for x in store().lines.of(ctx.container.id, ctx.actor.id)]
    out["plans"] = [shapes.plan(p) for p in store().plans.of(ctx.container.id, status=e.ACTIVE) if p.self_enrol]
    return out


@dataclass
class Join:
    plan: UUID
    dependants: list[Any] | None = None


@command("compensation.mine.enrol", permission=OWN, audiences=MEMBER)
def mine_enrol(ctx: Context, data: Join) -> dict[str, Any]:
    with refusals():
        return shapes.benefits([benefits.enrol(ctx, data.plan, None, dependants=data.dependants, by_self=True)])[0]


@command("compensation.mine.dependants", permission=OWN, audiences=MEMBER)
def mine_dependants(ctx: Context, data: Dependants) -> dict[str, Any]:
    with refusals():
        return shapes.benefits([benefits.change_dependants(ctx, data.id, data.dependants, by_self=True)])[0]


@command("compensation.mine.end", permission=OWN, audiences=MEMBER)
def mine_end(ctx: Context, data: End) -> dict[str, Any]:
    """Leave a plan you joined yourself."""
    with refusals():
        return shapes.benefits([benefits.end(ctx, data.id, data.end_on, by_self=True)])[0]


@command("compensation.team.propose", permission=OWN, audiences=MEMBER)
def team_propose(ctx: Context, data: Propose) -> dict[str, Any]:
    """As a manager, propose a raise, bonus or allowance for someone in your team; HR approve it."""
    with refusals():
        return shapes.changes([pay.propose(ctx, data.person, given_of(data, ("person",)), as_manager=True)])[0]


@query("compensation.team.proposals", permission=OWN, audiences=MEMBER)
def team_proposals(ctx: Context, data: Page) -> dict[str, Any]:
    """Proposals you made, and what became of them."""
    out = page_of(ctx, lambda after, limit: store().changes.page(ctx.container.id, after, limit,
                                                                 proposed_by=ctx.actor.id), data, lambda x: x)
    return {**out, "items": shapes.changes(out["items"])}


@command("compensation.team.cancel", permission=OWN, audiences=MEMBER)
def team_cancel(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.changes([pay.cancel(ctx, data.id)])[0]


OPERATIONS = [mine_show, mine_enrol, mine_dependants, mine_end, team_propose, team_proposals, team_cancel]
