"""A member's goals (``member``): their own to draft, propose and check in on; their team's, as a manager; and the
goals shown to the whole place."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import setting
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes
from .manage import Back, Close, Create, One, Update, given_of, measure_ops

MEMBER = ["member"]
OWN = "goals.own"
PERMISSIONS = [OWN]


@dataclass
class Whose(Page):
    person: UUID | None = None  # yourself unless one of your team is named
    status: str = ""


@query("goals.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context, data: Whose) -> dict[str, Any]:
    """Your goals, or as a manager one of your team's."""
    with refusals():
        people = [ctx.actor.id] if data.person in (None, ctx.actor.id) else setting.mine_or_team(ctx, data.person)
    out = page_of(ctx, lambda after, limit: store().goals.page(
        ctx.container.id, after, limit, people=people,
        statuses=[data.status] if data.status in e.STATUSES else []), data, lambda g: g)
    return {**out, "items": shapes.goals(out["items"])}


@query("goals.team.list", permission=OWN, audiences=MEMBER)
def team_list(ctx: Context, data: Whose) -> dict[str, Any]:
    """Your team's goals, as their manager: proposed ones unless a status is given."""
    with refusals():
        people = setting.mine_or_team(ctx, data.person)
    status = data.status if data.status in e.STATUSES else e.PROPOSED
    out = page_of(ctx, lambda after, limit: store().goals.page(
        ctx.container.id, after, limit, people=people, statuses=[status]), data, lambda g: g)
    return {**out, "items": shapes.goals(out["items"])}


@query("goals.place.list", permission=OWN, audiences=MEMBER)
def place_list(ctx: Context, data: Whose) -> dict[str, Any]:
    """Goals shown to the whole place: what everyone is working toward, and what yours can serve."""
    out = page_of(ctx, lambda after, limit: store().goals.page(ctx.container.id, after, limit, visible=True),
                  data, lambda g: g)
    return {**out, "items": shapes.goals(out["items"])}


@query("goals.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        g = setting.goal(ctx, data.id)
        if not setting.seen(ctx, g):
            raise Refused("no_such_goal")
        return shapes.full(g)


@command("goals.mine.create", permission=OWN, audiences=MEMBER)
def mine_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Draft your own goal to propose, or as a manager set one for one of your team, agreed at once."""
    with refusals():
        return shapes.goals([setting.create(ctx, given_of(data), as_staff=False)])[0]


@command("goals.mine.update", permission=OWN, audiences=MEMBER)
def mine_update(ctx: Context, data: Update) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.change(ctx, data.id, given_of(data), as_staff=False)])[0]


@command("goals.mine.propose", permission=OWN, audiences=MEMBER)
def mine_propose(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.propose(ctx, data.id)])[0]


@command("goals.mine.close", permission=OWN, audiences=MEMBER)
def mine_close(ctx: Context, data: Close) -> dict[str, Any]:
    """Say your goal is done; a manager may also say a team member's was missed or dropped, or reopen it."""
    with refusals():
        return shapes.goals([setting.close(ctx, data.id, data.status, as_staff=False)])[0]


@command("goals.mine.remove", permission=OWN, audiences=MEMBER)
def mine_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        setting.remove(ctx, data.id, as_staff=False)
    return {"removed": True}


@command("goals.team.agree", permission=OWN, audiences=MEMBER)
def team_agree(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.agree(ctx, data.id, as_staff=False)])[0]


@command("goals.team.send_back", permission=OWN, audiences=MEMBER)
def team_send_back(ctx: Context, data: Back) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.send_back(ctx, data.id, data.note, as_staff=False)])[0]


OPERATIONS = [mine_list, team_list, place_list, mine_show, mine_create, mine_update, mine_propose, mine_close,
              mine_remove, team_agree, team_send_back, *measure_ops(False, OWN, OWN, MEMBER, "goals.mine")]
