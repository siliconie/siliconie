"""Subscriptions for other packages: whether someone may do something because of a plan they pay for, and the
counters of what they use. ``ctx`` is in the place whose plans count.

    from siliconie.subscriptions.interface import api as subscriptions

    if not subscriptions.has_access(ctx, person, kind="gateway_api"):
        ...  # offer them subscriptions.plans_of_kind(ctx, "gateway_api")
    subscriptions.consume(ctx, person, "api_calls")  # Conflict limit_reached past a hard limit

    subscriptions.entitlement(ctx, person, "custom_domain")  # {"value": True, ...} or None

Only live subscriptions count: trialing, active, and past due (a grace period while a charge is tried again).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context
from siliconie.kernel.isolation import system_context

from ..application import credit, plans, subscribing, usage
from ..application.ports import store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes


def _live(ctx: Context, person: UUID) -> list[e.Subscription]:
    return [s for s in store().subscriptions.of_person(person, ctx.container.id) if s.grants_access]


def has_access(ctx: Context, person: UUID, *, plan_code: str = "", kind: str = "") -> bool:
    """Whether the person has a live subscription here: to the plan ``plan_code``, to a plan of ``kind``, or to
    any plan."""
    for s in _live(ctx, person):
        p = store().plans.get(s.plan_id)
        if p and (not plan_code or p.code == plan_code) and (not kind or p.kind == kind):
            return True
    return False


def subscriptions(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    """The person's live subscriptions here, each with its plan."""
    return [{**shapes.subscription(s), "plan": shapes.plan_brief(store().plans.get(s.plan_id))}
            for s in _live(ctx, person)]


def plans_of_kind(ctx: Context, kind: str) -> list[dict[str, Any]]:
    """The place's active plans of ``kind``, such as to offer them where they are needed."""
    return [shapes.plan_brief(p) for p in plans.of_kind(ctx.container.id, kind)]


def entitlement(ctx: Context, person: UUID, key: str) -> dict[str, Any] | None:
    """What the person's subscription here gives for ``key``: its ``value`` (a number's limit, true or false, or a
    text), and for a number what is ``used`` and ``remaining``. None when no live subscription has it."""
    sub = usage.subscription_with(ctx.container.id, person, key)
    if sub is None:
        return None
    u = next(u for u in usage.of(sub) if u.key == key)
    return {**shapes.usage(u), "value": u.limit, "subscription": sub.id}


def check(ctx: Context, person: UUID, key: str, amount: int = 1) -> dict[str, Any] | None:
    """Would using ``amount`` more of ``key`` be allowed? Changes nothing. None when no subscription has it."""
    sub = usage.subscription_with(ctx.container.id, person, key)
    return None if sub is None else shapes.decision(usage.check(sub, key, amount))


def consume(ctx: Context, person: UUID, key: str, amount: int = 1) -> dict[str, Any]:
    """Count ``amount`` more of ``key``. Refused (Conflict ``limit_reached``) past a hard limit, and
    (NotFound ``parameter_not_found``) when no live subscription has it; past a soft limit it counts and
    answers ``exceeded``."""
    from siliconie.kernel import NotFound

    sub = usage.subscription_with(ctx.container.id, person, key)
    if sub is None:
        raise NotFound(code="parameter_not_found")
    return shapes.decision(usage.consume(sub, key, amount))


def release(ctx: Context, person: UUID, key: str, amount: int = 1) -> None:
    """Give back ``amount`` of ``key``, such as when a seat is freed."""
    for s in store().subscriptions.of_person(person, ctx.container.id):
        if any(u.key == key for u in store().usages.of_subscription(s.id)):
            usage.release(s, key, amount)
            return


def plan(plan_id: UUID) -> dict[str, Any] | None:
    """One plan, whatever its place, with its visibility; None if there is none."""
    found = store().plans.get(plan_id)
    return None if found is None else shapes.plan(found)


def subscribed(person: UUID, plan_id: UUID) -> bool:
    """Whether the person has a live subscription to the plan."""
    return store().subscriptions.live_for(person, plan_id) is not None


def buy(there: Context, person: UUID, plan_id: UUID, amount: Decimal, currency: str, reference: str) -> UUID | None:
    """Someone paid ``amount`` for a plan elsewhere (a commerce order): it becomes their credit with the plan's place,
    once per ``reference``, and they are subscribed as if they had paid themselves. Answers the subscription, or
    None when they could not be subscribed and the money stays their credit. Asked again for the same reference,
    it answers their live subscription to the plan."""
    found = store().plans.get(plan_id)
    if found is None:
        return None
    added = credit.add(found.container_id, person, currency, Decimal(amount), e.PURCHASE, f"purchase:{reference}",
                       note="Bought")
    live = store().subscriptions.live_for(person, found.id)
    if not added:
        return live.id if live is not None else None
    with system_context(found.container_id) as place:
        try:
            return subscribing.start(place, person, found, source="purchase").id
        except Refused:
            return None
