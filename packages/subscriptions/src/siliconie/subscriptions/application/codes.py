"""Codes a place hands out that give one of its plans, such as for a training or a promotion.

A code names a plan, the day it ends, optionally the day it starts and how many may use it. A signed-in person who
redeems it gets the plan until the code's end, then it ends by itself; nothing is ever charged. Each person uses a
code once. Codes are unique across the platform, so a person types only the code.
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from . import plans, subscribing
from .checkout import person_of
from .plans import UNSET
from .ports import now, refusals, store


def _today() -> date:
    return now().date()


def create(ctx: Context, code: str, plan_id: UUID, ends_on: date, *, starts_on: date | None = None,
           max_uses: int | None = None, note: str = "") -> e.Code:
    p = plans.plan(ctx, plan_id)
    with refusals():
        found = rules.gift_code(code)
        uses = None if max_uses is None else rules.whole(max_uses, "max_uses", least=1, most=1_000_000)
        text = rules.text(note, "note", most=200)
    if starts_on is not None and starts_on > ends_on:
        raise Conflict(code="code_ends_before_start")
    if ends_on < _today():
        raise Conflict(code="code_already_ended")
    if store().codes.by_code(found) is not None:
        raise Conflict(code="code_taken")
    c = e.Code(id=new_id(), container_id=p.container_id, code=found, plan_id=p.id, ends_on=ends_on,
               starts_on=starts_on, max_uses=uses, note=text,
               created_by=ctx.actor.id if ctx.actor.kind == "person" else None, created_at=now())
    store().codes.add(c)
    return c


def change(ctx: Context, code_id: UUID, *, active: Any = UNSET, ends_on: Any = UNSET, max_uses: Any = UNSET,
           note: Any = UNSET) -> e.Code:
    """Pause or resume a code, or change its end, uses or note. Subscriptions it already gave keep their end."""
    c = store().codes.get(code_id)
    if c is None or c.container_id != ctx.container.id:
        raise NotFound(code="code_not_found")
    with refusals():
        if active is not UNSET:
            c.active = bool(active)
        if ends_on is not UNSET:
            c.ends_on = ends_on
        if max_uses is not UNSET:
            c.max_uses = None if max_uses is None else rules.whole(max_uses, "max_uses", least=1, most=1_000_000)
        if note is not UNSET:
            c.note = rules.text(note, "note", most=200)
    store().codes.save(c)
    return c


def listing(ctx: Context, before: str | None, limit: int) -> list[e.Code]:
    return store().codes.of_place(ctx.container.id, before, limit)


def _why_not(c: e.Code | None, person: UUID) -> str:
    if c is None:
        return "code_not_found"
    today = _today()
    if not c.active:
        return "code_paused"
    if c.starts_on is not None and today < c.starts_on:
        return "code_not_started"
    if today > c.ends_on:
        return "code_ended"
    if store().redemptions.find(c.id, person) is not None:
        return "code_already_used"
    if c.max_uses is not None and c.uses >= c.max_uses:
        return "code_used_up"
    return ""


def preview(ctx: Context, code: str) -> dict[str, Any]:
    """What a code would give, and whether the person may redeem it now."""
    person = person_of(ctx)
    c = store().codes.by_code(str(code or "").strip().upper())
    why = _why_not(c, person)
    if why == "code_not_found":
        raise NotFound(code=why)
    plan = store().plans.get(c.plan_id)
    if not why and store().subscriptions.live_for(person, plan.id) is not None:
        why = "already_subscribed"
    return {"code": c.code, "plan": plan, "ends_on": c.ends_on, "redeemable": not why, "reason": why}


def redeem(ctx: Context, code: str) -> e.Subscription:
    person = person_of(ctx)
    found = store().codes.by_code(str(code or "").strip().upper())
    if found is None:
        raise NotFound(code="code_not_found")
    with system_context(found.container_id) as there:
        c = store().codes.locked(found.id)
        why = _why_not(c, person)
        if why:
            raise Conflict(code=why)
        with refusals():
            sub = subscribing.start(there, person, store().plans.get(c.plan_id), source="code", ends_on=c.ends_on)
        c.uses += 1
        store().codes.save(c)
        store().redemptions.add(e.Redemption(id=new_id(), code_id=c.id, container_id=c.container_id, person=person,
                                             subscription_id=sub.id, created_at=now()))
    return sub
