"""Projects for the place's staff (``manage``): every project here."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import running
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import operations as o
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "projects.read", "projects.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Listing(Page):
    status: str = ""  # one status, or "open" for planning, active and on hold


@query("projects.project.list", permission=READ, audiences=MANAGE)
def project_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """Projects here, newest first, with how far their tasks are."""
    with refusals():
        if data.status and data.status != "open" and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_project_status")
    statuses = [e.PLANNING, e.ACTIVE, e.ON_HOLD] if data.status == "open" else [data.status] if data.status else []
    return page_of(ctx, lambda after, limit: store().projects.page(ctx.container.id, after, limit,
                                                                   statuses=statuses), data, shapes.brief)


@query("projects.project.show", permission=READ, audiences=MANAGE)
def project_show(ctx: Context, data: o.One) -> dict[str, Any]:
    """A project: its team, milestones, risks and issues, how its tasks stand, hours logged, and budget against
    spending."""
    return o.show(ctx, data, staff=True)


@dataclass
class Create:
    name: str
    code: str = ""
    description: str = ""
    goals: str = ""
    priority: str = e.MEDIUM
    start_on: date | None = None
    end_on: date | None = None
    budget: Decimal | None = None
    currency: str = "TZS"
    lead: UUID | None = None  # who leads it; yourself if not said


@command("projects.project.create", permission=WRITE, audiences=MANAGE)
def project_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Start a project, in planning, with its lead on the team. Its tasks are kept in tasks."""
    with refusals():
        p = running.create(ctx, vars(data))
    return shapes.project(p, running.role_of(p.id, ctx.actor.id))


@command("projects.project.update", permission=WRITE, audiences=MANAGE)
def project_update(ctx: Context, data: o.Update) -> dict[str, Any]:
    """Change a project or its status. A completed or cancelled one only reopens."""
    return o.update(ctx, data, staff=True)


@command("projects.member.add", permission=WRITE, audiences=MANAGE)
def member_add(ctx: Context, data: o.TeamMember) -> dict[str, Any]:
    """Put someone on the team as a lead, member or viewer, or change their role."""
    return o.add_member(ctx, data, staff=True)


@command("projects.member.remove", permission=WRITE, audiences=MANAGE)
def member_remove(ctx: Context, data: o.TeamMember) -> dict[str, Any]:
    """Take someone off the team. A project keeps at least one lead."""
    return o.remove_member(ctx, data, staff=True)


@command("projects.milestone.add", permission=WRITE, audiences=MANAGE)
def milestone_add(ctx: Context, data: o.AddMilestone) -> dict[str, Any]:
    """Add a milestone. Tasks can be grouped under it."""
    return o.add_milestone(ctx, data, staff=True)


@command("projects.milestone.update", permission=WRITE, audiences=MANAGE)
def milestone_update(ctx: Context, data: o.ChangeMilestone) -> dict[str, Any]:
    """Change a milestone, or mark it reached or missed. The team hears when it is reached."""
    return o.update_milestone(ctx, data, staff=True)


@command("projects.milestone.remove", permission=WRITE, audiences=MANAGE)
def milestone_remove(ctx: Context, data: o.One) -> dict[str, Any]:
    """Remove a milestone."""
    return o.remove_milestone(ctx, data, staff=True)


@command("projects.risk.raise", permission=WRITE, audiences=MANAGE)
def risk_raise(ctx: Context, data: o.RaiseRisk) -> dict[str, Any]:
    """Note a risk to watch or an issue already happening. The leads hear of it."""
    return o.raise_risk(ctx, data, staff=True)


@command("projects.risk.update", permission=WRITE, audiences=MANAGE)
def risk_update(ctx: Context, data: o.ChangeRisk) -> dict[str, Any]:
    """Change a risk or issue: its plan, owner, or status."""
    return o.update_risk(ctx, data, staff=True)


@query("projects.cost.list", permission=READ, audiences=MANAGE)
def cost_list(ctx: Context, data: o.Costs) -> dict[str, Any]:
    """What a project has spent, newest first."""
    return o.costs(ctx, data, staff=True)


@command("projects.cost.add", permission=WRITE, audiences=MANAGE)
def cost_add(ctx: Context, data: o.AddCost) -> dict[str, Any]:
    """Record money spent on a project, against its budget."""
    return o.add_cost(ctx, data, staff=True)


@command("projects.cost.remove", permission=WRITE, audiences=MANAGE)
def cost_remove(ctx: Context, data: o.One) -> dict[str, Any]:
    """Take back a cost recorded by mistake."""
    return o.remove_cost(ctx, data, staff=True)


OPERATIONS = [project_list, project_show, project_create, project_update, member_add, member_remove, milestone_add,
              milestone_update, milestone_remove, risk_raise, risk_update, cost_list, cost_add, cost_remove]
