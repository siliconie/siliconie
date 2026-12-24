"""The work behind both audiences: staff (``manage``) run every project here; a project's own team (``member``)
reaches it through their role on it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, page_of

from ..application import running
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes


@dataclass
class One:
    id: UUID


def show(ctx: Context, data: One, *, staff: bool) -> dict[str, Any]:
    with refusals():
        p = running.get(ctx, data.id, staff=staff)
    return shapes.project(p, running.role_of(p.id, ctx.actor.id))


@dataclass
class Update:
    id: UUID
    name: str | None = None
    code: str | None = None
    description: str | None = None
    goals: str | None = None
    status: str | None = None  # planning, active, on_hold, completed or cancelled
    priority: str | None = None
    start_on: date | None = None
    end_on: date | None = None
    budget: Decimal | None = None
    currency: str | None = None


def update(ctx: Context, data: Update, *, staff: bool) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        p = running.update(ctx, data.id, given, staff=staff)
    return shapes.project(p, running.role_of(p.id, ctx.actor.id))


@dataclass
class TeamMember:
    project: UUID
    person: UUID
    role: str = e.MEMBER  # lead, member or viewer


def add_member(ctx: Context, data: TeamMember, *, staff: bool) -> dict[str, Any]:
    with refusals():
        running.add_member(ctx, data.project, data.person, data.role, staff=staff)
        return show(ctx, One(data.project), staff=staff)


def remove_member(ctx: Context, data: TeamMember, *, staff: bool) -> dict[str, Any]:
    with refusals():
        running.remove_member(ctx, data.project, data.person, staff=staff)
        return show(ctx, One(data.project), staff=staff)


@dataclass
class AddMilestone:
    project: UUID
    title: str
    due_on: date | None = None


def add_milestone(ctx: Context, data: AddMilestone, *, staff: bool) -> dict[str, Any]:
    with refusals():
        m = running.add_milestone(ctx, data.project, data.title, data.due_on, staff=staff)
    return {"id": m.id, "title": m.title, "due_on": m.due_on, "status": m.status}


@dataclass
class ChangeMilestone:
    id: UUID
    title: str | None = None
    due_on: date | None = None
    status: str | None = None  # open, reached or missed


def update_milestone(ctx: Context, data: ChangeMilestone, *, staff: bool) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        m = running.update_milestone(ctx, data.id, given, staff=staff)
    return {"id": m.id, "title": m.title, "due_on": m.due_on, "status": m.status, "reached_at": m.reached_at}


def remove_milestone(ctx: Context, data: One, *, staff: bool) -> dict[str, Any]:
    with refusals():
        running.remove_milestone(ctx, data.id, staff=staff)
    return {"removed": True}


@dataclass
class RaiseRisk:
    project: UUID
    title: str
    kind: str = e.RISK  # risk (might happen) or issue (happening)
    description: str = ""
    impact: str = e.MEDIUM
    likelihood: str = ""
    plan: str = ""
    owner: UUID | None = None


def raise_risk(ctx: Context, data: RaiseRisk, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.risk(running.raise_risk(ctx, data.project, vars(data), staff=staff))


@dataclass
class ChangeRisk:
    id: UUID
    title: str | None = None
    description: str | None = None
    impact: str | None = None
    likelihood: str | None = None
    plan: str | None = None
    owner: UUID | None = None
    status: str | None = None  # open, handling or resolved


def update_risk(ctx: Context, data: ChangeRisk, *, staff: bool) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        return shapes.risk(running.update_risk(ctx, data.id, given, staff=staff))


@dataclass
class AddCost:
    project: UUID
    description: str
    amount: Decimal
    on: date | None = None
    category: str = ""


def add_cost(ctx: Context, data: AddCost, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.cost(running.add_cost(ctx, data.project, vars(data), staff=staff))


def remove_cost(ctx: Context, data: One, *, staff: bool) -> dict[str, Any]:
    with refusals():
        running.remove_cost(ctx, data.id, staff=staff)
    return {"removed": True}


@dataclass
class Costs(Page):
    project: UUID | None = None


def costs(ctx: Context, data: Costs, *, staff: bool) -> dict[str, Any]:
    with refusals():
        p = running.get(ctx, data.project, staff=staff)
        if not staff and running.role_of(p.id, ctx.actor.id) != e.LEAD:
            raise Refused("not_a_lead")
    return page_of(ctx, lambda after, limit: store().costs.page(p.id, after, limit), data, shapes.cost)
