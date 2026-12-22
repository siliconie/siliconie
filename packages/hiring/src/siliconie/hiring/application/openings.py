"""Openings: a job a place is hiring for, from a draft to open, on hold, filled or closed."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, position_title, scorecards, store, today

FIELDS = ("title", "position", "description", "location", "employment_type", "headcount", "public", "closes_on",
          "stages", "criteria", "questions", "hiring_manager", "pay_min", "pay_max", "currency")


def opening(ctx: Context, opening_id: Any, *, lock: bool = False) -> e.Opening:
    key = as_uuid(opening_id, "id") or new_id()
    found = (store().openings.locked if lock else store().openings.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_opening")
    return found


def is_open(o: e.Opening) -> bool:
    return o.status == e.OPEN and (o.closes_on is None or o.closes_on >= today())


def _apply(ctx: Context, o: e.Opening, given: dict[str, Any]) -> None:
    from siliconie.container.interface import api as containers

    if "title" in given:
        o.title = rules.text(given["title"], "title", 200, needed=True)
    if "position" in given:
        o.position_id = as_uuid(given["position"], "position")
        if o.position_id is not None:
            title = position_title(ctx.container.id, o.position_id)
            if title is None:
                raise Rejected("position", "no_such_position")
            o.title = o.title or title
    if "description" in given:
        o.description = rules.text(given["description"], "description", 20000)
    if "location" in given:
        o.location = rules.text(given["location"], "location", 200)
    if "employment_type" in given:
        if given["employment_type"] not in e.EMPLOYMENT_TYPES:
            raise Rejected("employment_type", "invalid_employment_type")
        o.employment_type = given["employment_type"]
    if "headcount" in given:
        if not isinstance(given["headcount"], int) or not 1 <= given["headcount"] <= 1000:
            raise Rejected("headcount", "invalid_headcount")
        o.headcount = given["headcount"]
    if "public" in given:
        o.public = bool(given["public"])
    if "closes_on" in given:
        o.closes_on = given["closes_on"]
    if "stages" in given:
        if o.status != e.DRAFT and store().applications.of_opening(o.id, status=e.ACTIVE):
            raise Refused("opening_has_applications")
        o.stages = rules.stages(given["stages"])
    if "criteria" in given:
        sc = scorecards()
        o.criteria = sc.check(given["criteria"]) if sc and given["criteria"] else list(given["criteria"] or [])
    if "questions" in given:
        o.questions = rules.strings(given["questions"], "questions", 20, 500)
    if "hiring_manager" in given:
        o.hiring_manager_id = as_uuid(given["hiring_manager"], "hiring_manager")
        if o.hiring_manager_id and not containers.is_member(o.hiring_manager_id, ctx.container.id,
                                                            through_ancestors=True):
            raise Rejected("hiring_manager", "hiring_not_a_member")
    if "pay_min" in given:
        o.pay_min = rules.money(given["pay_min"], "pay_min")
    if "pay_max" in given:
        o.pay_max = rules.money(given["pay_max"], "pay_max")
    if "currency" in given:
        o.currency = rules.currency(given["currency"])
    if o.pay_min is not None and o.pay_max is not None and o.pay_max < o.pay_min:
        raise Rejected("pay_max", "pay_range_upside_down")
    if (o.pay_min is not None or o.pay_max is not None) and not o.currency:
        raise Rejected("currency", "required")


def create(ctx: Context, given: dict[str, Any]) -> e.Opening:
    o = e.Opening(id=new_id(), container_id=ctx.container.id, title="", created_at=now())
    _apply(ctx, o, {"title": given.get("title", ""), **{k: v for k, v in given.items() if k in FIELDS}})
    if not o.title:
        raise Rejected("title", "required")
    store().openings.add(o)
    return o


def change(ctx: Context, opening_id: Any, given: dict[str, Any]) -> e.Opening:
    o = opening(ctx, opening_id, lock=True)
    if o.status in (e.FILLED, e.CLOSED):
        raise Refused("opening_closed")
    _apply(ctx, o, {k: v for k, v in given.items() if k in FIELDS})
    store().openings.save(o)
    return o


MOVES = {e.OPEN: (e.DRAFT, e.ON_HOLD), e.ON_HOLD: (e.OPEN,), e.CLOSED: (e.DRAFT, e.OPEN, e.ON_HOLD)}


def set_status(ctx: Context, opening_id: Any, status: str) -> e.Opening:
    o = opening(ctx, opening_id, lock=True)
    if status not in MOVES:
        raise Rejected("status", "invalid_opening_status")
    if o.status not in MOVES[status]:
        raise Refused("opening_closed" if o.status in (e.FILLED, e.CLOSED) else "opening_" + o.status)
    if status == e.OPEN and o.closes_on and o.closes_on < today():
        raise Rejected("closes_on", "closes_in_the_past")
    o.status = status
    if status == e.OPEN and o.opened_at is None:
        o.opened_at = now()
    store().openings.save(o)
    return o


def summary(o: e.Opening) -> dict[str, Any]:
    found = store().applications.of_opening(o.id)
    by_stage = {s: 0 for s in o.stages}
    for a in found:
        if a.status == e.ACTIVE:
            by_stage[a.stage] = by_stage.get(a.stage, 0) + 1
    return {"applications": len(found), "active": sum(by_stage.values()), "by_stage": by_stage,
            "hired": sum(1 for a in found if a.status == e.HIRED)}
