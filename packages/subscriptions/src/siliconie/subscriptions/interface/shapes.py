"""How subscriptions' records are shown."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain import entities as e


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def totals(by_currency: dict[str, Any]) -> dict[str, Any]:
    return {cur: ({k: money(v) if isinstance(v, Decimal) else v for k, v in t.items()} if isinstance(t, dict)
                  else money(t)) for cur, t in by_currency.items()}


def category(c: e.Category) -> dict[str, Any]:
    return {"id": c.id, "code": c.code, "name": c.name, "description": c.description, "position": c.position,
            "status": c.status}


def parameter(p: e.Parameter) -> dict[str, Any]:
    return {"key": p.key, "name": p.name, "value_type": p.value_type, "limit": p.limit, "unit": p.unit,
            "description": p.description, "enforcement": p.enforcement, "reset": p.reset, "position": p.position}


def plan_brief(p: e.Plan | None) -> dict[str, Any] | None:
    if p is None:
        return None
    return {"id": p.id, "place": p.container_id, "code": p.code, "name": p.name, "price": money(p.price),
            "currency": p.currency, "interval": p.interval, "every": p.every, "status": p.status}


def plan(p: e.Plan, parameters: list[e.Parameter] | None = None) -> dict[str, Any]:
    out = {**plan_brief(p), "trial_days": p.trial_days, "description": p.description, "features": p.features,
           "benefits": p.benefits, "category": p.category_id, "labels": p.labels, "badge": p.badge, "kind": p.kind,
           "position": p.position, "visibility": p.visibility, "free": p.free, "created_at": p.created_at,
           "updated_at": p.updated_at}
    if parameters is not None:
        out["parameters"] = [parameter(x) for x in parameters]
    return out


def usage(u: e.Usage) -> dict[str, Any]:
    limit = u.limit if u.value_type == "number" else None
    return {"key": u.key, "name": u.name, "value_type": u.value_type, "limit": u.limit, "unit": u.unit,
            "enforcement": u.enforcement, "reset": u.reset, "used": u.used if u.value_type == "number" else None,
            "remaining": None if limit is None else max(limit - u.used, 0)}


def decision(d: e.Decision) -> dict[str, Any]:
    return {"key": d.key, "allowed": d.allowed, "exceeded": d.exceeded, "enforcement": d.enforcement,
            "amount": d.amount, "used_before": d.used_before, "used_after": d.used_after, "limit": d.limit,
            "remaining": d.remaining}


def subscription(s: e.Subscription | None) -> dict[str, Any] | None:
    if s is None:
        return None
    return {"id": s.id, "place": s.container_id, "plan": s.plan_id, "subscriber": s.subscriber,
            "currency": s.currency, "status": s.status, "grants_access": s.grants_access, "source": s.source,
            "period_start": s.period_start, "period_end": s.period_end, "next_billing_at": s.next_billing_at,
            "failed_count": s.failed_count, "cancel_at_period_end": s.cancel_at_period_end,
            "canceled_at": s.canceled_at, "cancel_reason": s.cancel_reason or None, "ends_on": s.ends_on,
            "pays_by_phone": bool(s.pay_phone), "created_at": s.created_at}


def row(r: dict[str, Any]) -> dict[str, Any]:
    """A subscription with its plan and subscriber, for a place's managers."""
    return {"subscription": subscription(r["subscription"]), "plan": plan_brief(r["plan"]),
            "subscriber_name": r["subscriber_name"], "paid": money(r["paid"]), "charges": r["charges"],
            "last_charged_at": r["last_charged_at"]}


def entry(x: e.Entry) -> dict[str, Any]:
    return {"id": x.id, "place": x.container_id, "person": x.person, "currency": x.currency,
            "amount": money(x.amount), "kind": x.kind, "subscription": x.subscription_id, "plan": x.plan_id,
            "period_start": x.period_start, "note": x.note, "created_at": x.created_at}


def action(a: e.Action) -> dict[str, Any]:
    return {"id": a.id, "action": a.action, "actor": a.actor, "detail": a.detail, "note": a.note,
            "created_at": a.created_at}


def detail(d: dict[str, Any]) -> dict[str, Any]:
    return {**row(d), "usage": [usage(u) for u in d["usage"]], "credit": money(d["credit"]),
            "history": [entry(x) for x in d["history"]], "actions": [action(a) for a in d["actions"]]}


def checkout(result: dict[str, Any]) -> dict[str, Any]:
    """A checkout, the payment it asked for, and the subscription it pays or made. No checkout: done at once."""
    c: e.Checkout | None = result["checkout"]
    paid = result.get("payment") or None
    return {"status": c.state if c else "done", "checkout": None if c is None else {
        "id": c.id, "kind": c.kind, "amount": money(c.amount), "currency": c.currency, "state": c.state,
        "detail": c.detail or None, "plan": c.plan_id, "subscription": c.subscription_id,
        "created_at": c.created_at},
        "payment": None if paid is None else {k: paid.get(k) for k in ("id", "status", "next_url", "detail")},
        "subscription": subscription(result.get("subscription"))}


def code(c: e.Code, p: e.Plan | None = None) -> dict[str, Any]:
    return {"id": c.id, "code": c.code, "plan": plan_brief(p) if p else c.plan_id, "ends_on": c.ends_on,
            "starts_on": c.starts_on, "max_uses": c.max_uses, "uses": c.uses, "active": c.active, "note": c.note,
            "created_at": c.created_at}


def overview(o: dict[str, Any]) -> dict[str, Any]:
    return {"plans": [{**r, "plan": plan_brief(r["plan"]), "monthly_recurring": money(r["monthly_recurring"]),
                       "revenue_total": money(r["revenue_total"]), "revenue_30d": money(r["revenue_30d"])}
                      for r in o["plans"]],
            "totals": totals(o["totals"])}


def revenue(r: dict[str, Any]) -> dict[str, Any]:
    return {"days": r["days"], "total": totals(r["total"]),
            "by_plan": [{"plan": plan_brief(x["plan"]), "currency": x["currency"], "amount": money(x["amount"]),
                         "charges": x["charges"]} for x in r["by_plan"]],
            "by_category": [{"category": x["category"], "totals": totals(x["totals"])} for x in r["by_category"]],
            "daily": [{**x, "amount": money(x["amount"])} for x in r["daily"]]}
