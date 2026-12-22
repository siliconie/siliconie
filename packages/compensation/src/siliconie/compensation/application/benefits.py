"""Benefit plans, and the people enrolled in them."""
from __future__ import annotations

from datetime import date
from typing import Any

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import BenefitStarted
from .ports import as_uuid, now, store, today

FIELDS = ("name", "type", "description", "provider", "cost", "currency", "employer_share", "dependants",
          "self_enrol")


def plan(ctx: Context, plan_id: Any, *, usable: bool = False) -> e.Plan:
    found = store().plans.get(as_uuid(plan_id, "plan") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_benefit_plan")
    if usable and found.status != e.ACTIVE:
        raise Refused("plan_retired")
    return found


def _apply(p: e.Plan, given: dict[str, Any]) -> None:
    if "name" in given:
        p.name = rules.text(given["name"], "name", 200, needed=True)
    if "type" in given:
        if given["type"] not in e.BENEFIT_TYPES:
            raise Rejected("type", "invalid_benefit_type")
        p.type = given["type"]
    for name, most in (("description", 10000), ("provider", 200)):
        if name in given:
            setattr(p, name, rules.text(given[name], name, most))
    if "cost" in given:
        p.cost = rules.money(given["cost"], "cost")
    if "currency" in given:
        p.currency = rules.currency(given["currency"]) if given["currency"] else ""
    if p.cost is not None and not p.currency:
        raise Rejected("currency", "required")
    if "employer_share" in given:
        p.employer_share = rules.percent(given["employer_share"], "employer_share")
    if "dependants" in given:
        if not isinstance(given["dependants"], int) or not 0 <= given["dependants"] <= 20:
            raise Rejected("dependants", "too_many_dependants")
        p.dependants = given["dependants"]
    if "self_enrol" in given:
        p.self_enrol = bool(given["self_enrol"])


def create(ctx: Context, given: dict[str, Any]) -> e.Plan:
    p = e.Plan(id=new_id(), container_id=ctx.container.id, name="", type=given.get("type") or "other",
               created_at=now())
    _apply(p, {"name": given.get("name", ""), "type": p.type, **{k: v for k, v in given.items() if k in FIELDS}})
    store().plans.add(p)
    return p


def change(ctx: Context, plan_id: Any, given: dict[str, Any]) -> e.Plan:
    p = plan(ctx, plan_id)
    _apply(p, {k: v for k, v in given.items() if k in FIELDS})
    store().plans.save(p)
    return p


def retire(ctx: Context, plan_id: Any, retired: bool) -> e.Plan:
    """Retired: nobody new joins; those in it stay until ended."""
    p = plan(ctx, plan_id)
    p.status = e.RETIRED if retired else e.ACTIVE
    store().plans.save(p)
    return p


def benefit(ctx: Context, benefit_id: Any, *, lock: bool = False) -> e.Benefit:
    key = as_uuid(benefit_id, "id") or new_id()
    found = (store().benefits.locked if lock else store().benefits.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_benefit")
    return found


def enrol(ctx: Context, plan_id: Any, person: Any, *, start_on: date | None = None, dependants: Any = None,
          by_self: bool = False) -> e.Benefit:
    p = plan(ctx, plan_id, usable=True)
    if by_self and not p.self_enrol:
        raise Refused("plan_by_hr")
    who = ctx.actor.id if by_self else as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "compensation_not_a_member")
    if store().benefits.of(ctx.container.id, plan=p.id, person=who, status=e.ACTIVE):
        raise Refused("already_in_plan")
    b = e.Benefit(id=new_id(), container_id=p.container_id, plan_id=p.id, person_id=who,
                  start_on=start_on or today(), dependants=rules.dependants(dependants or [], p.dependants),
                  created_at=now())
    store().benefits.add(b)
    ctx.emit(BenefitStarted(benefit=b.id, person=who, container=b.container_id))
    return b


def change_dependants(ctx: Context, benefit_id: Any, dependants: Any, *, by_self: bool) -> e.Benefit:
    b = benefit(ctx, benefit_id, lock=True)
    if by_self and b.person_id != ctx.actor.id:
        raise Refused("no_such_benefit")
    if b.status != e.ACTIVE:
        raise Refused("benefit_ended")
    b.dependants = rules.dependants(dependants, store().plans.get(b.plan_id).dependants)
    store().benefits.save(b)
    return b


def end(ctx: Context, benefit_id: Any, end_on: date | None, *, by_self: bool) -> e.Benefit:
    b = benefit(ctx, benefit_id, lock=True)
    if by_self and (b.person_id != ctx.actor.id or not store().plans.get(b.plan_id).self_enrol):
        raise Refused("no_such_benefit")
    if b.status != e.ACTIVE:
        raise Refused("benefit_ended")
    b.end_on = end_on or today()
    if b.end_on < b.start_on:
        raise Rejected("end_on", "ends_before_it_starts")
    b.status = e.ENDED
    store().benefits.save(b)
    return b
