"""Feedback any time, and improvement plans."""
from __future__ import annotations

from typing import Any

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Given, PlanStarted
from .ports import as_uuid, manager_of, now, store, team_of


def give(ctx: Context, to: Any, kind: Any, said: Any, to_manager: bool) -> e.Feedback:
    who = as_uuid(to, "to")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("to", "appraisals_not_a_member")
    if who == ctx.actor.id:
        raise Rejected("to", "feedback_to_yourself")
    if kind not in e.FEEDBACK_KINDS:
        raise Rejected("kind", "invalid_feedback_kind")
    f = e.Feedback(id=new_id(), container_id=ctx.container.id, from_id=ctx.actor.id, to_id=who, kind=kind,
                   text=rules.text(said, "text", 2000, needed=True), to_manager=bool(to_manager), created_at=now())
    store().feedbacks.add(f)
    ctx.emit(Given(feedback=f.id, to=who, container=f.container_id))
    return f


# -- improvement plans ----------------------------------------------------------------------------------------------
def plan(ctx: Context, plan_id: Any, *, as_staff: bool) -> e.Plan:
    found = store().plans.get(as_uuid(plan_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_plan")
    if not as_staff and ctx.actor.id not in (found.person_id, found.manager_id):
        raise Refused("no_such_plan")
    return found


def start(ctx: Context, person: Any, given: dict[str, Any], *, as_staff: bool) -> e.Plan:
    """HR, or a manager for their team, set what someone must do by a day. One open plan at a time."""
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "appraisals_not_a_member")
    if not as_staff and who not in team_of(ctx.container.id, ctx.actor.id):
        raise Rejected("person", "not_in_your_team")
    if store().plans.open_for(ctx.container.id, who) is not None:
        raise Refused("plan_open")
    start_on, end_on = given.get("start_on"), given.get("end_on")
    if start_on is None or end_on is None:
        raise Rejected("start_on" if start_on is None else "end_on", "required")
    if end_on <= start_on:
        raise Rejected("end_on", "ends_before_it_starts")
    p = e.Plan(id=new_id(), container_id=ctx.container.id, person_id=who,
               manager_id=manager_of(ctx.container.id, who) or (None if as_staff else ctx.actor.id),
               reason=rules.text(given.get("reason"), "reason", 4000, needed=True), start_on=start_on,
               end_on=end_on, items=rules.items(given.get("items") or []), created_by=ctx.actor.id,
               created_at=now())
    if not p.items:
        raise Rejected("items", "required")
    store().plans.add(p)
    ctx.emit(PlanStarted(plan=p.id, person=who, container=p.container_id))
    return p


def change(ctx: Context, plan_id: Any, given: dict[str, Any], *, as_staff: bool) -> e.Plan:
    p = plan(ctx, plan_id, as_staff=as_staff)
    if not as_staff and ctx.actor.id != p.manager_id:
        raise Refused("no_such_plan")
    p = store().plans.locked(p.id)
    if p.status != e.ACTIVE:
        raise Refused("plan_closed")
    if "items" in given:
        p.items = rules.items(given["items"])
    if given.get("end_on") is not None:
        if given["end_on"] <= p.start_on:
            raise Rejected("end_on", "ends_before_it_starts")
        p.end_on = given["end_on"]
    store().plans.save(p)
    return p


def close(ctx: Context, plan_id: Any, status: str, outcome: Any, *, as_staff: bool) -> e.Plan:
    p = plan(ctx, plan_id, as_staff=as_staff)
    if not as_staff and ctx.actor.id != p.manager_id:
        raise Refused("no_such_plan")
    if status not in e.PLAN_ENDS:
        raise Rejected("status", "invalid_plan_outcome")
    p = store().plans.locked(p.id)
    if p.status != e.ACTIVE:
        raise Refused("plan_closed")
    p.status, p.outcome, p.closed_at = status, rules.text(outcome, "outcome", 4000, needed=True), now()
    store().plans.save(p)
    return p


def acknowledge(ctx: Context, plan_id: Any) -> e.Plan:
    p = store().plans.locked(plan(ctx, plan_id, as_staff=False).id)
    if p.person_id != ctx.actor.id:
        raise Refused("no_such_plan")
    if p.acknowledged_at is not None:
        raise Refused("already_acknowledged")
    p.acknowledged_at = now()
    store().plans.save(p)
    return p


