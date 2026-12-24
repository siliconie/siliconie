"""Running projects. The place's staff run every project. A project's own team: its leads run it (team,
milestones, risks, costs, status), members work on it (its tasks, raising risks and issues) and viewers follow it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Added, Raised, Reached, StatusChanged
from .ports import as_uuid, now, store


def role_of(project_id: UUID, person: UUID) -> str | None:
    found = store().members.find(project_id, person)
    return found.role if found else None


def get(ctx: Context, project_id: Any, *, staff: bool, lead: bool = False, work: bool = False,
        lock: bool = False) -> e.Project:
    """A project here the caller may reach: staff always; otherwise a member (a lead when ``lead``, a lead or member
    when ``work``)."""
    key = as_uuid(project_id, "id")
    p = store().projects.locked(key) if lock else store().projects.get(key)
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_project")
    if staff:
        return p
    role = role_of(p.id, ctx.actor.id)
    if role is None:
        raise Refused("no_such_project")
    if (lead and role != e.LEAD) or (work and role == e.VIEWER):
        raise Refused("not_a_lead" if lead else "only_viewing")
    return p


def _apply(p: e.Project, given: dict[str, Any]) -> None:
    if "name" in given:
        p.name = rules.text(given["name"], "name", 200, needed=True)
    if "code" in given:
        p.code = rules.text(given["code"], "code", 20).upper()
    if "description" in given:
        p.description = rules.text(given["description"], "description", 20000)
    if "goals" in given:
        p.goals = rules.text(given["goals"], "goals", 5000)
    if given.get("priority") is not None:
        p.priority = rules.choice(given["priority"], "priority", e.LEVELS, "invalid_severity")
    for k in ("start_on", "end_on"):
        if k in given:
            setattr(p, k, rules.day(given[k], k))
    if "budget" in given:
        p.budget = rules.money(given["budget"], "budget")
    if given.get("currency"):
        p.currency = rules.currency(given["currency"])
    if p.start_on and p.end_on and p.end_on < p.start_on:
        raise Rejected("end_on", "ends_before_it_starts")


def create(ctx: Context, given: dict[str, Any]) -> e.Project:
    at = now()
    p = e.Project(id=new_id(), container_id=ctx.container.id, name="", created_by=ctx.actor.id, created_at=at,
                  updated_at=at)
    _apply(p, given)
    if not p.name:
        raise Rejected("name", "required")
    store().projects.add(p)
    lead = as_uuid(given.get("lead"), "lead") or ctx.actor.id
    _join(ctx, p, lead, e.LEAD)
    return p


def update(ctx: Context, project_id: Any, given: dict[str, Any], *, staff: bool) -> e.Project:
    p = get(ctx, project_id, staff=staff, lead=True, lock=True)
    status = given.pop("status", None)
    if p.status in e.CLOSED and (given or status not in (None, e.ACTIVE, e.PLANNING)):
        raise Refused("project_closed")
    _apply(p, given)
    if status is not None and status != p.status:
        p.status = rules.choice(status, "status", e.STATUSES, "invalid_project_status")
        p.closed_at = now() if status in e.CLOSED else None
        ctx.emit(StatusChanged(project=p.id, container=p.container_id, status=status, by=ctx.actor.id))
    p.updated_at = now()
    store().projects.save(p)
    ctx.changed("projects.project", resource=p.id)
    return p


# -- the team -------------------------------------------------------------------------------------------------------
def _join(ctx: Context, p: e.Project, person: UUID, role: str) -> e.Member:
    if not containers.is_member(person, p.container_id):
        raise Rejected("person", "not_a_member_here")
    found = store().members.find(p.id, person)
    if found is not None:
        found.role = role
        store().members.save(found)
        return found
    if len(store().members.of(p.id)) >= e.MOST_MEMBERS:
        raise Rejected("person", "team_full")
    m = e.Member(id=new_id(), project_id=p.id, person_id=person, role=role, added_at=now())
    store().members.add(m)
    ctx.emit(Added(project=p.id, container=p.container_id, person=person, role=role, by=ctx.actor.id))
    ctx.changed("projects.project", resource=p.id)
    return m


def add_member(ctx: Context, project_id: Any, person: Any, role: Any, *, staff: bool) -> e.Member:
    p = get(ctx, project_id, staff=staff, lead=True)
    if p.status in e.CLOSED:
        raise Refused("project_closed")
    return _join(ctx, p, as_uuid(person, "person"), rules.choice(role or e.MEMBER, "role", e.ROLES, "invalid_role"))


def remove_member(ctx: Context, project_id: Any, person: Any, *, staff: bool) -> None:
    p = get(ctx, project_id, staff=staff, lead=True)
    found = store().members.find(p.id, as_uuid(person, "person"))
    if found is None:
        raise Refused("no_such_member")
    leads = [m for m in store().members.of(p.id) if m.role == e.LEAD]
    if found.role == e.LEAD and len(leads) == 1:
        raise Refused("last_lead")
    store().members.remove(found.id)
    ctx.changed("projects.project", resource=p.id)


# -- milestones -----------------------------------------------------------------------------------------------------
def milestone(ctx: Context, milestone_id: Any, *, staff: bool) -> tuple[e.Project, e.Milestone]:
    m = store().milestones.get(as_uuid(milestone_id, "id"))
    if m is None:
        raise Refused("no_such_milestone")
    return get(ctx, m.project_id, staff=staff, lead=True), m


def add_milestone(ctx: Context, project_id: Any, title: Any, due_on: Any, *, staff: bool) -> e.Milestone:
    p = get(ctx, project_id, staff=staff, lead=True)
    have = store().milestones.of(p.id)
    if len(have) >= e.MOST_MILESTONES:
        raise Rejected("title", "too_many_project_milestones")
    m = e.Milestone(id=new_id(), project_id=p.id, title=rules.text(title, "title", 200, needed=True),
                    due_on=rules.day(due_on, "due_on"), position=len(have))
    store().milestones.add(m)
    ctx.changed("projects.project", resource=p.id)
    return m


def update_milestone(ctx: Context, milestone_id: Any, given: dict[str, Any], *, staff: bool) -> e.Milestone:
    p, m = milestone(ctx, milestone_id, staff=staff)
    if "title" in given:
        m.title = rules.text(given["title"], "title", 200, needed=True)
    if "due_on" in given:
        m.due_on = rules.day(given["due_on"], "due_on")
    status = given.get("status")
    if status is not None and status != m.status:
        m.status = rules.choice(status, "status", e.MILESTONE_STATUSES, "invalid_milestone_status")
        m.reached_at = now() if status == e.REACHED else None
        if status == e.REACHED:
            ctx.emit(Reached(milestone=m.id, project=p.id, container=p.container_id))
    store().milestones.save(m)
    ctx.changed("projects.project", resource=p.id)
    return m


def remove_milestone(ctx: Context, milestone_id: Any, *, staff: bool) -> None:
    p, m = milestone(ctx, milestone_id, staff=staff)
    store().milestones.remove(m.id)
    ctx.changed("projects.project", resource=p.id)


# -- risks and issues -----------------------------------------------------------------------------------------------
def raise_risk(ctx: Context, project_id: Any, given: dict[str, Any], *, staff: bool) -> e.Risk:
    p = get(ctx, project_id, staff=staff, work=True)
    kind = rules.choice(given.get("kind") or e.RISK, "kind", (e.RISK, e.ISSUE), "invalid_risk_kind")
    r = e.Risk(id=new_id(), project_id=p.id, kind=kind, title=rules.text(given.get("title"), "title", 200, needed=True),
               description=rules.text(given.get("description"), "description", 5000),
               impact=rules.choice(given.get("impact") or e.MEDIUM, "impact", e.LEVELS, "invalid_severity"),
               likelihood=rules.choice(given["likelihood"], "likelihood", e.LEVELS, "invalid_severity")
               if kind == e.RISK and given.get("likelihood") else "",
               plan=rules.text(given.get("plan"), "plan", 5000), raised_by=ctx.actor.id, raised_at=now())
    owner = as_uuid(given.get("owner"), "owner")
    if owner is not None:
        if role_of(p.id, owner) is None:
            raise Rejected("owner", "not_on_the_team")
        r.owner_id = owner
    store().risks.add(r)
    ctx.emit(Raised(risk=r.id, project=p.id, container=p.container_id, kind=kind))
    ctx.changed("projects.project", resource=p.id)
    return r


def update_risk(ctx: Context, risk_id: Any, given: dict[str, Any], *, staff: bool) -> e.Risk:
    r = store().risks.get(as_uuid(risk_id, "id"))
    if r is None:
        raise Refused("no_such_risk")
    p = get(ctx, r.project_id, staff=staff, work=True)
    if not staff and role_of(p.id, ctx.actor.id) != e.LEAD and ctx.actor.id not in (r.owner_id, r.raised_by):
        raise Refused("not_a_lead")
    for k, most in (("title", 200), ("description", 5000), ("plan", 5000)):
        if k in given:
            setattr(r, k, rules.text(given[k], k, most, needed=k == "title"))
    for k in ("impact", "likelihood"):
        if given.get(k):
            setattr(r, k, rules.choice(given[k], k, e.LEVELS, "invalid_severity"))
    if "owner" in given:
        owner = as_uuid(given["owner"], "owner")
        if owner is not None and role_of(p.id, owner) is None:
            raise Rejected("owner", "not_on_the_team")
        r.owner_id = owner
    if given.get("status"):
        r.status = rules.choice(given["status"], "status", e.RISK_STATUSES, "invalid_risk_status")
        r.resolved_at = now() if r.status == e.RESOLVED else None
    store().risks.save(r)
    ctx.changed("projects.project", resource=p.id)
    return r


# -- costs ----------------------------------------------------------------------------------------------------------
def add_cost(ctx: Context, project_id: Any, given: dict[str, Any], *, staff: bool) -> e.Cost:
    p = get(ctx, project_id, staff=staff, lead=True)
    amount = rules.money(given.get("amount"), "amount")
    if not amount:
        raise Rejected("amount", "out_of_range")
    c = e.Cost(id=new_id(), project_id=p.id, description=rules.text(given.get("description"), "description", 300,
                                                                    needed=True),
               amount=amount, on=rules.day(given.get("on"), "on") or now().date(),
               category=rules.text(given.get("category"), "category", 60), by=ctx.actor.id, created_at=now())
    store().costs.add(c)
    ctx.changed("projects.project", resource=p.id)
    return c


def remove_cost(ctx: Context, cost_id: Any, *, staff: bool) -> None:
    c = store().costs.get(as_uuid(cost_id, "id"))
    if c is None:
        raise Refused("no_such_cost")
    p = get(ctx, c.project_id, staff=staff, lead=True)
    store().costs.remove(c.id)
    ctx.changed("projects.project", resource=p.id)
