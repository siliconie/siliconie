"""Who may do what to a goal, and setting, changing and closing goals."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import progress
from .events import Changed, Proposed, Returned
from .ports import approver_of, as_uuid, now, store, team_of

STAFF, MANAGER, OWNER = "staff", "manager", "owner"
DEEPEST = 6


def _by(ctx: Context) -> UUID | None:
    return None if ctx.actor.system else ctx.actor.id


def goal(ctx: Context, goal_id: Any) -> e.Goal:
    found = store().goals.get(as_uuid(goal_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_goal")
    return found


def role(ctx: Context, g: e.Goal, *, as_staff: bool) -> str:
    """Staff may do anything to the place's goals; a person to their own; a manager to their team's."""
    if as_staff:
        return STAFF
    if g.person_id is not None and g.person_id == ctx.actor.id:
        return OWNER
    if g.person_id is not None and approver_of(g.container_id, g.person_id) == ctx.actor.id:
        return MANAGER
    raise Refused("no_such_goal")


def seen(ctx: Context, g: e.Goal) -> bool:
    """Whether a member may see a goal: their own or their team's, or one shown to the whole place."""
    if g.visibility == e.PLACE and g.status not in (e.DRAFT, e.PROPOSED):
        return True
    try:
        role(ctx, g, as_staff=False)
        return True
    except Refused:
        return False


def _parent(ctx: Context, value: Any, g: e.Goal) -> UUID | None:
    """A goal here or in a place above, still open or done, that is not this one or under it."""
    pid = as_uuid(value, "parent")
    if pid is None:
        return None
    found = store().goals.get(pid)
    places = {ctx.container.id, *(a.id for a in containers.ancestors(ctx.container.id))}
    if found is None or found.container_id not in places:
        raise Rejected("parent", "no_such_parent")
    if found.status in (e.DROPPED, e.MISSED):
        raise Rejected("parent", "parent_closed")
    depth, at = 1, found
    while at is not None:
        if at.id == g.id:
            raise Rejected("parent", "parent_loop")
        depth += 1
        if depth > DEEPEST:
            raise Rejected("parent", "goal_too_deep")
        at = store().goals.get(at.parent_id) if at.parent_id else None
    return pid


def _apply(ctx: Context, g: e.Goal, given: dict[str, Any]) -> None:
    if "title" in given:
        g.title = rules.text(given["title"], "title", 200, needed=True)
    if "description" in given:
        g.description = rules.text(given["description"], "description", 4000)
    if "start_on" in given:
        g.start_on = given["start_on"]
    if "due_on" in given:
        g.due_on = given["due_on"]
    if g.start_on and g.due_on and g.due_on < g.start_on:
        raise Rejected("due_on", "due_before_start")
    if "visibility" in given:
        if given["visibility"] not in e.VISIBILITIES:
            raise Rejected("visibility", "invalid_goal_visibility")
        g.visibility = given["visibility"]
    if "weight" in given:
        g.weight = rules.number(given["weight"], "weight", low=rules.Decimal("0.1"), high=rules.Decimal(100))
    if "manual" in given:
        g.manual = bool(given["manual"])
    if "parent" in given:
        g.parent_id = _parent(ctx, given["parent"], g)


def create(ctx: Context, given: dict[str, Any], *, as_staff: bool) -> e.Goal:
    """Staff set any goal here, of the place or a member; a manager sets one for their team, agreed at once; a
    member drafts their own, to propose."""
    person = as_uuid(given.get("person"), "person")
    if not as_staff:
        person = person or ctx.actor.id
        if person != ctx.actor.id and person not in team_of(ctx.container.id, ctx.actor.id):
            raise Rejected("person", "not_in_your_team")
        if person == ctx.actor.id and ctx.settings("goals.self_set") is False:
            raise Refused("goals_set_by_managers")
    if person is not None and not containers.is_member(person, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "goals_not_a_member")
    g = e.Goal(id=new_id(), container_id=ctx.container.id, title="", person_id=person, created_by=_by(ctx),
               created_at=now())
    _apply(ctx, g, {"title": "", **given})
    if as_staff or person != ctx.actor.id:
        if not given.get("draft"):
            g.status, g.agreed_by, g.agreed_at = e.ACTIVE, _by(ctx), now()
    store().goals.add(g)
    if g.status == e.ACTIVE:
        ctx.emit(Changed(goal=g.id, person=g.person_id, container=g.container_id, status=g.status, by=_by(ctx)))
    progress.recompute(g.parent_id)
    return g


def change(ctx: Context, goal_id: Any, given: dict[str, Any], *, as_staff: bool) -> e.Goal:
    g = goal(ctx, goal_id)
    who = role(ctx, g, as_staff=as_staff)
    if g.status in e.CLOSED:
        raise Refused("goal_closed")
    if who == OWNER and g.status != e.DRAFT:
        raise Refused("goal_agreed")
    old_parent = g.parent_id
    _apply(ctx, g, given)
    store().goals.save(g)
    progress.recompute(g.id)
    if old_parent != g.parent_id:
        progress.recompute(old_parent)
    return store().goals.get(g.id)


def propose(ctx: Context, goal_id: Any) -> e.Goal:
    """A member sends their draft to their manager, or HR, to agree."""
    g = store().goals.locked(goal(ctx, goal_id).id)
    if role(ctx, g, as_staff=False) != OWNER:
        raise Refused("no_such_goal")
    if g.status != e.DRAFT:
        raise Refused("goal_not_draft")
    g.status = e.PROPOSED
    store().goals.save(g)
    ctx.emit(Proposed(goal=g.id, person=g.person_id, container=g.container_id,
                      approver=approver_of(g.container_id, g.person_id)))
    return g


def agree(ctx: Context, goal_id: Any, *, as_staff: bool) -> e.Goal:
    g = store().goals.locked(goal(ctx, goal_id).id)
    if role(ctx, g, as_staff=as_staff) == OWNER:
        raise Refused("own_goal")
    if g.status != e.PROPOSED:
        raise Refused("goal_not_proposed")
    g.status, g.agreed_by, g.agreed_at = e.ACTIVE, _by(ctx), now()
    store().goals.save(g)
    ctx.emit(Changed(goal=g.id, person=g.person_id, container=g.container_id, status=g.status, by=_by(ctx)))
    return g


def send_back(ctx: Context, goal_id: Any, note: Any, *, as_staff: bool) -> e.Goal:
    g = store().goals.locked(goal(ctx, goal_id).id)
    if role(ctx, g, as_staff=as_staff) == OWNER:
        raise Refused("own_goal")
    if g.status != e.PROPOSED:
        raise Refused("goal_not_proposed")
    said = rules.text(note, "note", 1000, needed=True)
    g.status = e.DRAFT
    store().goals.save(g)
    ctx.emit(Returned(goal=g.id, person=g.person_id, container=g.container_id, note=said))
    return g


def close(ctx: Context, goal_id: Any, status: str, *, as_staff: bool) -> e.Goal:
    """Done, missed or dropped; or ``active`` again. A member may only say their own is done."""
    g = store().goals.locked(goal(ctx, goal_id).id)
    who = role(ctx, g, as_staff=as_staff)
    if status not in (e.ACTIVE, *e.CLOSED):
        raise Rejected("status", "invalid_goal_status")
    if who == OWNER and status != e.DONE:
        raise Refused("ask_your_manager")
    if status == e.ACTIVE:
        if g.status not in e.CLOSED:
            raise Refused("goal_not_closed")
        g.closed_at = None
    else:
        if g.status != e.ACTIVE:
            raise Refused("goal_not_active")
        g.closed_at = now()
    g.status = status
    store().goals.save(g)
    ctx.emit(Changed(goal=g.id, person=g.person_id, container=g.container_id, status=g.status, by=_by(ctx)))
    progress.recompute(g.parent_id)
    return g


def remove(ctx: Context, goal_id: Any, *, as_staff: bool) -> None:
    g = goal(ctx, goal_id)
    who = role(ctx, g, as_staff=as_staff)
    if who != STAFF and g.status not in (e.DRAFT, e.PROPOSED):
        raise Refused("goal_agreed")
    if store().goals.children(g.id):
        raise Refused("goal_has_goals_under_it")
    for m in store().measures.of(g.id):
        store().measures.remove(m.id)
    store().goals.remove(g.id)
    progress.recompute(g.parent_id)


def mine_or_team(ctx: Context, person: UUID | None) -> list[UUID]:
    """Whose goals a member lists: theirs, one of their team, or their whole team."""
    team = team_of(ctx.container.id, ctx.actor.id)
    if person is None:
        return team
    if person != ctx.actor.id and person not in team:
        raise Refused("no_such_goal")
    return [person]


