"""What a place's managers see of, and do to, the subscriptions to its plans.

Income figures are the charges taken from subscribers' credit. Recurring income is what live, paying subscriptions
bring in a month at their plans' current prices. Every action on a subscription is kept as its history.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as people
from siliconie.kernel import Context, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import subscribing, usage
from .ports import now, refusals, store

STATUSES = (e.TRIALING, e.LIVE_ACTIVE, e.PAST_DUE, e.CANCELED)


def _sum(rows: dict[str, Decimal], currency: str, amount: Decimal) -> None:
    rows[currency] = rows.get(currency, Decimal("0.00")) + amount


def overview(container_id: UUID | None) -> dict[str, Any]:
    """Each plan with its subscribers by status, its recurring income, and what it brought in all and in the last
    30 days; with totals by currency."""
    counts = store().subscriptions.counts(container_id)
    every = {p: (c, a, n) for p, c, a, n in store().credit.charged(container_id)}
    recent = {p: (c, a, n) for p, c, a, n in store().credit.charged(container_id, now() - timedelta(days=30))}
    shown = store().plans.of_place(container_id, archived=True) if container_id else [
        p for pid in counts if (p := store().plans.get(pid)) is not None]
    rows, totals = [], {}
    for p in shown:
        c = counts.get(p.id, {})
        live = sum(c.get(s, 0) for s in e.LIVE)
        paying = c.get(e.LIVE_ACTIVE, 0) + c.get(e.PAST_DUE, 0)
        mrr = Decimal("0.00") if p.free else rules.monthly(p) * paying
        total, last30 = every.get(p.id, (p.currency, Decimal("0"), 0))[1], recent.get(p.id, (0, Decimal("0")))[1]
        rows.append({"plan": p, "counts": {s: c.get(s, 0) for s in STATUSES}, "subscribers": sum(c.values()),
                     "live": live, "monthly_recurring": mrr, "revenue_total": total, "revenue_30d": last30})
        t = totals.setdefault(p.currency, {"monthly_recurring": Decimal("0.00"), "revenue_total": Decimal("0.00"),
                                           "revenue_30d": Decimal("0.00"), "live": 0, "subscribers": 0})
        t["monthly_recurring"] += mrr
        t["revenue_total"] += total
        t["revenue_30d"] += last30
        t["live"] += live
        t["subscribers"] += sum(c.values())
    return {"plans": rows, "totals": totals}


def revenue(container_id: UUID, days: int) -> dict[str, Any]:
    """What charges brought over the last ``days``: in all, by plan, by category and by day."""
    since = now() - timedelta(days=days)
    total: dict[str, Decimal] = {}
    by_category: dict[str, dict[str, Decimal]] = {}
    by_plan = []
    for plan_id, currency, amount, n in store().credit.charged(container_id, since):
        p = store().plans.get(plan_id)
        _sum(total, currency, amount)
        cat = store().categories.get(p.category_id) if p and p.category_id else None
        _sum(by_category.setdefault(cat.name if cat else "", {}), currency, amount)
        by_plan.append({"plan": p, "currency": currency, "amount": amount, "charges": n})
    return {"days": days, "total": total, "by_plan": by_plan,
            "by_category": [{"category": k, "totals": v} for k, v in sorted(by_category.items())],
            "daily": [{"day": d, "currency": c, "amount": a}
                      for d, c, a in store().credit.charged_daily(container_id, since)]}


def subscription(ctx: Context, subscription_id: UUID, container_id: UUID | None = None) -> e.Subscription:
    sub = store().subscriptions.get(subscription_id)
    place = container_id if container_id is not None else ctx.container.id
    if sub is None or sub.container_id != place:
        raise NotFound(code="subscription_not_found")
    return sub


def rows(subs: list[e.Subscription]) -> list[dict[str, Any]]:
    """Subscriptions with their plans, subscribers and what each was charged."""
    totals = store().credit.subscription_totals([s.id for s in subs])
    names = people.actors({s.subscriber for s in subs})
    found = {}
    out = []
    for s in subs:
        if s.plan_id not in found:
            found[s.plan_id] = store().plans.get(s.plan_id)
        paid, charges, last = totals.get(s.id, (Decimal("0.00"), 0, None))
        who = names.get(s.subscriber)
        out.append({"subscription": s, "plan": found[s.plan_id], "subscriber_name": who.display_name if who else "",
                    "paid": paid, "charges": charges, "last_charged_at": last})
    return out


def detail(sub: e.Subscription) -> dict[str, Any]:
    return {**rows([sub])[0], "usage": usage.of(sub),
            "credit": store().credit.balance(sub.container_id, sub.subscriber, sub.currency),
            "history": store().credit.entries(None, None, 100, subscription_id=sub.id),
            "actions": store().actions.of_subscription(sub.id)}


def _log(ctx: Context, sub: e.Subscription, action: str, detail: dict | None = None, note: str = "") -> None:
    with refusals():
        text = rules.note(note, "note", 1000)
    store().actions.add(e.Action(id=new_id(), container_id=sub.container_id, subscription_id=sub.id,
                                 actor=ctx.actor.id if ctx.actor.kind == "person" else None, action=action,
                                 detail=detail or {}, note=text, created_at=now()))


def cancel(ctx: Context, subscription_id: UUID, *, reason: str = "", at_period_end: bool = False) -> e.Subscription:
    """End a subscription now, or when its paid period does."""
    sub = store().subscriptions.locked(subscription(ctx, subscription_id).id)
    with refusals():
        if at_period_end:
            subscribing.at_period_end(sub, True)
        else:
            subscribing.cancel(ctx, sub, "by_manager", ctx.actor.id if ctx.actor.kind == "person" else None)
    _log(ctx, sub, "cancel_at_period_end" if at_period_end else "cancel", note=reason)
    return sub


def resume(ctx: Context, subscription_id: UUID, *, reason: str = "") -> e.Subscription:
    """Take back an end at the period's end."""
    sub = store().subscriptions.locked(subscription(ctx, subscription_id).id)
    with refusals():
        subscribing.at_period_end(sub, False)
    _log(ctx, sub, "resume", note=reason)
    return sub


def grant(ctx: Context, subscription_id: UUID, days: int, *, reason: str = "") -> e.Subscription:
    sub = store().subscriptions.locked(subscription(ctx, subscription_id).id)
    with refusals():
        days = rules.whole(days, "days", least=1, most=rules.MAX_GRANT_DAYS)
        subscribing.grant_days(sub, days)
    _log(ctx, sub, "grant_days", {"days": days}, reason)
    return sub


def retry(ctx: Context, subscription_id: UUID, *, reason: str = "") -> dict[str, Any]:
    """Charge a past-due subscription again now."""
    sub = store().subscriptions.locked(subscription(ctx, subscription_id).id)
    outcome = subscribing.pay_due(ctx, sub)
    _log(ctx, sub, "retry", {"outcome": outcome}, reason)
    return {"outcome": outcome, "subscription": store().subscriptions.get(sub.id)}


def note(ctx: Context, subscription_id: UUID, text: str) -> e.Subscription:
    sub = subscription(ctx, subscription_id)
    with refusals():
        if not rules.note(text, "note", 1000):
            raise Rejected("note", "required")
    _log(ctx, sub, "note", note=text)
    return sub


def give_credit(ctx: Context, person: UUID, amount: str, currency: str, reason: str) -> Decimal:
    """Give someone credit here, such as to make up for a problem. Answers their new balance."""
    from . import credit

    with refusals():
        money = rules.amount(amount)
        cur = rules.currency(currency or ctx.settings("payments.currency") or "TZS")
        why = rules.text(reason, "reason", most=200, required=True)
    credit.add(ctx.container.id, person, cur, money, e.GRANT, f"grant:{new_id()}", note=why)
    subscribing.retry_past_due(ctx, person, cur)
    return credit.balance(ctx.container.id, person, cur)
