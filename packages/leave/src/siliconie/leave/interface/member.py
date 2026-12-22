"""A member's own leave (``member``): kinds and balances, asking and cancelling, who is away, and for managers, their
team's requests to decide."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import timedelta
from typing import Any

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import requests
from ..application.ports import refusals, store, team_of, today
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes
from .manage import Ask, Between, Decide, One, Year, _year

MEMBER = ["member"]
OWN = "leave.own"
PERMISSIONS = [OWN]


def _given(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if (v := getattr(data, f.name)) is not None}


@query("leave.kinds.list", permission=OWN, audiences=MEMBER)
def kinds_list(ctx: Context) -> dict[str, Any]:
    return {"items": [shapes.kind(k) for k in store().kinds.of(ctx.container.id)]}


@query("leave.mine.balances", permission=OWN, audiences=MEMBER)
def mine_balances(ctx: Context, data: Year) -> dict[str, Any]:
    with refusals():
        return {"items": shapes.balances(ctx.container.id, ctx.actor.id, _year(data.year))}


@dataclass
class Mine(Page):
    status: str = ""


@query("leave.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context, data: Mine) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().requests.page(
        ctx.container.id, after, limit, statuses=[data.status] if data.status in e.STATUSES else [],
        person=ctx.actor.id), data, lambda r: r)
    return {**out, "items": shapes.requests(out["items"])}


@query("leave.mine.preview", permission=OWN, audiences=MEMBER)
def mine_preview(ctx: Context, data: Ask) -> dict[str, Any]:
    """How many days a request would take, and what would be left."""
    with refusals():
        return requests.preview(ctx, ctx.actor.id, _given(data))


@command("leave.mine.request", permission=OWN, audiences=MEMBER)
def mine_request(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask for leave. It goes to your manager, or the place's approval flow, or its HR people."""
    with refusals():
        return shapes.requests([requests.ask(ctx, ctx.actor.id, _given(data))])[0]


@command("leave.mine.cancel", permission=OWN, audiences=MEMBER)
def mine_cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Take back a request that waits, or approved leave that has not started."""
    with refusals():
        return shapes.requests([requests.cancel(ctx, data.id, as_staff=False)])[0]


@query("leave.team.list", permission=OWN, audiences=MEMBER)
def team_list(ctx: Context, data: Mine) -> dict[str, Any]:
    """Requests you decide, as their manager: waiting ones unless a status is given."""
    status = data.status if data.status in e.STATUSES else e.PENDING
    out = page_of(ctx, lambda after, limit: store().requests.page(
        ctx.container.id, after, limit, statuses=[status], approver=ctx.actor.id), data, lambda r: r)
    return {**out, "items": shapes.requests(out["items"])}


@command("leave.team.decide", permission=OWN, audiences=MEMBER)
def team_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.requests([requests.decide(ctx, data.id, data.answer, data.note, as_staff=False)])[0]


@query("leave.away.list", permission=OWN, audiences=MEMBER)
def away_list(ctx: Context, data: Between) -> dict[str, Any]:
    """Who is away between two days: names and days only. Managers see their team; others, everyone here."""
    start = data.start or today()
    end = data.end or start + timedelta(days=14)
    with refusals():
        if end < start or (end - start).days > 92:
            raise Rejected("end", "invalid_range")
    team = team_of(ctx.container.id, ctx.actor.id)
    found = store().requests.away(ctx.container.id, start, end, people=team or None)
    return {"start": start, "end": end, "items": shapes.requests(found, private=False)}


OPERATIONS = [kinds_list, mine_balances, mine_list, mine_preview, mine_request, mine_cancel, team_list, team_decide,
              away_list]
