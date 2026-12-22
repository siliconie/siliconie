"""A member's training (``member``): courses on offer, their enrolments and requests; and as a manager, their
team's."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import enrolments
from ..application.ports import refusals, store, team_of
from ..domain import entities as e
from . import shapes
from .manage import Decide

MEMBER = ["member"]
OWN = "training.own"
PERMISSIONS = [OWN]


@query("training.catalogue", permission=OWN, audiences=MEMBER)
def catalogue(ctx: Context) -> dict[str, Any]:
    """Active courses here, with their sessions still to come."""
    found = store().courses.page(ctx.container.id, None, 200, status=e.ACTIVE)
    return {"items": [{**shapes.course(c), "sessions": [shapes.session(s) for s in store().sessions.of_course(
        c.id, status=e.SCHEDULED)]} for c in found]}


@query("training.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context) -> dict[str, Any]:
    return {"items": shapes.enrolments(store().enrolments.of(ctx.container.id, person=ctx.actor.id))}


@dataclass
class Ask:
    course: UUID
    session: UUID | None = None
    reason: str = ""


@command("training.mine.request", permission=OWN, audiences=MEMBER)
def mine_request(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask to join a course open to requests: your manager decides, or HR."""
    with refusals():
        return shapes.enrolments([enrolments.request(ctx, data.course, data.session, data.reason)])[0]


@dataclass
class Leave:
    id: UUID
    reason: str = ""


@command("training.mine.withdraw", permission=OWN, audiences=MEMBER)
def mine_withdraw(ctx: Context, data: Leave) -> dict[str, Any]:
    with refusals():
        return shapes.enrolments([enrolments.withdraw(ctx, data.id, data.reason, as_staff=False)])[0]


@dataclass
class Rate:
    id: UUID
    rating: int  # 1 to 5
    comment: str = ""


@command("training.mine.rate", permission=OWN, audiences=MEMBER)
def mine_rate(ctx: Context, data: Rate) -> dict[str, Any]:
    """How a course you finished was."""
    with refusals():
        return shapes.enrolments([enrolments.rate(ctx, data.id, data.rating, data.comment)])[0]


@query("training.team.list", permission=OWN, audiences=MEMBER)
def team_list(ctx: Context) -> dict[str, Any]:
    """Your team's enrolments and requests, as their manager."""
    team = team_of(ctx.container.id, ctx.actor.id)
    return {"items": shapes.enrolments(store().enrolments.of(ctx.container.id, people=team) if team else [])}


@command("training.team.decide", permission=OWN, audiences=MEMBER)
def team_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Approve or decline a request from someone you manage."""
    with refusals():
        return shapes.enrolments([enrolments.decide(ctx, data.id, data.approve, data.reason, as_staff=False)])[0]


OPERATIONS = [catalogue, mine_list, mine_request, mine_withdraw, mine_rate, team_list, team_decide]
