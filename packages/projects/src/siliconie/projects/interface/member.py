"""Projects for their teams (``member``): the projects you are on. Leads run theirs; members raise risks and
issues and work its tasks (through tasks); viewers follow along."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import running
from ..application.ports import store
from . import operations as o
from . import shapes

MEMBER = ["member"]
TEAM = "projects.team"
PERMISSIONS = [TEAM]


@query("projects.mine.list", permission=TEAM, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Projects here you are on, newest first, with your role."""
    ids = store().members.projects_of(ctx.actor.id)
    return page_of(ctx, lambda after, limit: store().projects.page(ctx.container.id, after, limit, ids=ids), data,
                   lambda p: shapes.brief(p, running.role_of(p.id, ctx.actor.id)))


@query("projects.mine.show", permission=TEAM, audiences=MEMBER)
def mine_show(ctx: Context, data: o.One) -> dict[str, Any]:
    """A project you are on."""
    return o.show(ctx, data, staff=False)


@command("projects.mine.update", permission=TEAM, audiences=MEMBER)
def mine_update(ctx: Context, data: o.Update) -> dict[str, Any]:
    """Change a project you lead, or its status."""
    return o.update(ctx, data, staff=False)


@command("projects.team.add", permission=TEAM, audiences=MEMBER)
def team_add(ctx: Context, data: o.TeamMember) -> dict[str, Any]:
    """Put someone on a team you lead."""
    return o.add_member(ctx, data, staff=False)


@command("projects.team.remove", permission=TEAM, audiences=MEMBER)
def team_remove(ctx: Context, data: o.TeamMember) -> dict[str, Any]:
    """Take someone off a team you lead."""
    return o.remove_member(ctx, data, staff=False)


@command("projects.team.milestone_add", permission=TEAM, audiences=MEMBER)
def milestone_add(ctx: Context, data: o.AddMilestone) -> dict[str, Any]:
    """Add a milestone to a project you lead."""
    return o.add_milestone(ctx, data, staff=False)


@command("projects.team.milestone_update", permission=TEAM, audiences=MEMBER)
def milestone_update(ctx: Context, data: o.ChangeMilestone) -> dict[str, Any]:
    """Change a milestone in a project you lead, or mark it reached."""
    return o.update_milestone(ctx, data, staff=False)


@command("projects.team.risk_raise", permission=TEAM, audiences=MEMBER)
def risk_raise(ctx: Context, data: o.RaiseRisk) -> dict[str, Any]:
    """Raise a risk or issue in a project you work on."""
    return o.raise_risk(ctx, data, staff=False)


@command("projects.team.risk_update", permission=TEAM, audiences=MEMBER)
def risk_update(ctx: Context, data: o.ChangeRisk) -> dict[str, Any]:
    """Change a risk or issue you own or raised, or any in a project you lead."""
    return o.update_risk(ctx, data, staff=False)


@query("projects.team.cost_list", permission=TEAM, audiences=MEMBER)
def cost_list(ctx: Context, data: o.Costs) -> dict[str, Any]:
    """What a project you lead has spent."""
    return o.costs(ctx, data, staff=False)


@command("projects.team.cost_add", permission=TEAM, audiences=MEMBER)
def cost_add(ctx: Context, data: o.AddCost) -> dict[str, Any]:
    """Record money spent on a project you lead."""
    return o.add_cost(ctx, data, staff=False)


OPERATIONS = [mine_list, mine_show, mine_update, team_add, team_remove, milestone_add, milestone_update, risk_raise,
              risk_update, cost_list, cost_add]
