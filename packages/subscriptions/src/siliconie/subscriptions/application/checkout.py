"""Checkout: pay, then get what you asked for.

Subscribing, paying a period that is due, and adding credit each ask the payer for what their credit does not
cover, by mobile money or card, as a charge in the plan's place with the purpose ``subscriptions.checkout`` and the
checkout's id as reference. When the payment succeeds its money becomes the payer's credit first, then the
checkout completes. If it cannot (they subscribed meanwhile, or the plan was archived), the money stays their
credit, for their next charge.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, KernelError, NotFound, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import MOBILE_MONEY

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import credit, plans, subscribing
from .ports import now, refusals, store

log = logging.getLogger("siliconie.subscriptions")

PURPOSE = "subscriptions.checkout"


@dataclass
class Pay:
    """How the payer pays: ``phone`` is the mobile number that confirms, or for a card their email or phone."""

    phone: str = ""
    network: str = ""
    method: str = ""  # "card", or empty for mobile money
    payer: dict = field(default_factory=dict)
    return_url: str = ""


def person_of(ctx: Context) -> UUID:
    if not ctx.actor.is_a("person"):
        raise Conflict(code="sign_in_to_subscribe")
    return ctx.actor.id


def _mobile(pay: Pay) -> bool:
    return pay.method in ("", MOBILE_MONEY)


def _begin(there: Context, kind: str, person: UUID, amount: Decimal, currency: str, pay: Pay, *,
           plan: e.Plan | None = None, sub: e.Subscription | None = None) -> tuple[e.Checkout, dict[str, Any]]:
    if not pay.phone:
        raise Conflict(code="payer_account_required")
    at = now()
    c = e.Checkout(id=new_id(), container_id=there.container.id, kind=kind, person=person, amount=amount,
                   currency=currency, plan_id=plan.id if plan else (sub.plan_id if sub else None),
                   subscription_id=sub.id if sub else None, phone=pay.phone if _mobile(pay) else "",
                   network=pay.network if _mobile(pay) else "", created_at=at, updated_at=at)
    store().checkouts.add(c)
    what = plan.name if plan else ("Credit" if kind == e.CREDIT else "Subscription")
    paid = payments.collect(there, amount, pay.phone, purpose=PURPOSE, reference=str(c.id), network=pay.network,
                            method=pay.method or MOBILE_MONEY, currency=currency, description=what[:100],
                            person=person, payer=pay.payer or None, return_url=pay.return_url)
    c.payment_id = UUID(str(paid["id"]))
    store().checkouts.save(c)
    return c, paid


def subscribe(ctx: Context, plan_id: UUID, pay: Pay, use_credit: bool = True) -> dict[str, Any]:
    """Subscribe to a plan, paying what credit does not cover. A trial, a free plan, or enough credit subscribes
    at once."""
    person, plan = person_of(ctx), plans.find(plan_id)
    if not plans.visible(plan, person):
        raise NotFound(code="plan_not_found")
    with system_context(plan.container_id) as there:
        if store().subscriptions.live_for(person, plan.id) is not None:
            raise Conflict(code="already_subscribed")
        trial = plan.trial_days > 0 and not store().subscriptions.ever(person, plan.id)
        have = credit.balance(plan.container_id, person, plan.currency) if use_credit else Decimal("0")
        owed = Decimal("0") if plan.free or trial else max(Decimal("0"), plan.price - have)
        if owed <= 0:
            with refusals():
                sub = subscribing.start(there, person, plan, source="credit" if not (plan.free or trial) else
                                        "checkout", phone=pay.phone if _mobile(pay) else "",
                                        network=pay.network if _mobile(pay) else "")
            return {"checkout": None, "payment": None, "subscription": sub}
        c, paid = _begin(there, e.SUBSCRIBE, person, owed, plan.currency, pay, plan=plan)
        return {"checkout": c, "payment": paid, "subscription": None}


def pay_due(ctx: Context, subscription_id: UUID, pay: Pay, use_credit: bool = True) -> dict[str, Any]:
    """Pay a past-due period of one's own subscription."""
    person = person_of(ctx)
    sub = store().subscriptions.get(subscription_id)
    if sub is None or sub.subscriber != person:
        raise NotFound(code="subscription_not_found")
    if sub.status != e.PAST_DUE:
        raise Conflict(code="nothing_due")
    plan = store().plans.get(sub.plan_id)
    with system_context(sub.container_id) as there:
        have = credit.balance(sub.container_id, person, sub.currency) if use_credit else Decimal("0")
        owed = max(Decimal("0"), plan.price - have)
        if owed <= 0:
            subscribing.pay_due(there, store().subscriptions.locked(sub.id))
            return {"checkout": None, "payment": None, "subscription": store().subscriptions.get(sub.id)}
        c, paid = _begin(there, e.RENEWAL, person, owed, sub.currency, pay, sub=sub)
        return {"checkout": c, "payment": paid, "subscription": sub}


def top_up(ctx: Context, container_id: UUID, amount: Any, pay: Pay, currency: str = "") -> dict[str, Any]:
    """Add credit with a place, for its plans. What is past due there is charged from it once it is paid."""
    person = person_of(ctx)
    with system_context(container_id) as there:
        with refusals():
            money = rules.amount(amount)
            cur = rules.currency(currency or there.settings("payments.currency") or "TZS")
        c, paid = _begin(there, e.CREDIT, person, money, cur, pay)
        return {"checkout": c, "payment": paid, "subscription": None}


def ask_again(there: Context, sub: e.Subscription, plan: e.Plan) -> None:
    """Ask a past-due subscriber, on the number that paid before, for what their credit lacks. Once per try."""
    if store().checkouts.waiting_for(sub.id) is not None:
        return
    owed = plan.price - credit.balance(sub.container_id, sub.subscriber, sub.currency)
    if owed <= 0:
        return
    try:
        _begin(there, e.RENEWAL, sub.subscriber, owed, sub.currency, Pay(phone=sub.pay_phone,
                                                                         network=sub.pay_network), sub=sub)
    except KernelError as exc:  # the subscriber can still pay from their own screen
        log.warning("Could not ask subscription %s to pay again: %s", sub.id, exc)


def mine(ctx: Context, checkout_id: UUID, check: bool = False) -> dict[str, Any]:
    """One's own checkout, with how its payment went. ``check`` asks the provider now."""
    person = person_of(ctx)
    c = store().checkouts.get(checkout_id)
    if c is None or c.person != person:
        raise NotFound(code="checkout_not_found")
    with system_context(c.container_id) as there:
        if check and c.state == e.WAITING and c.payment_id is not None:
            payments.check(there, c.payment_id)
        paid = payments.payment(there, c.payment_id) if c.payment_id else None
    c = store().checkouts.get(checkout_id)
    sub = store().subscriptions.get(c.subscription_id) if c.subscription_id else None
    return {"checkout": c, "payment": paid, "subscription": sub}


def _complete(there: Context, c: e.Checkout) -> None:
    credit.add(c.container_id, c.person, c.currency, c.amount, e.TOPUP, f"checkout:{c.id}")
    c.state, c.updated_at = e.DONE, now()
    if c.kind == e.SUBSCRIBE:
        plan = store().plans.get(c.plan_id)
        try:
            sub = subscribing.start(there, c.person, plan, phone=c.phone, network=c.network)
            c.subscription_id = sub.id
        except Refused as exc:  # the money stays their credit
            c.state, c.detail = e.FAILED, exc.code
    elif c.kind == e.RENEWAL:
        sub = store().subscriptions.locked(c.subscription_id)
        if sub is not None:
            if c.phone:
                sub.pay_phone, sub.pay_network = c.phone, c.network
                store().subscriptions.save(sub)
            subscribing.pay_due(there, sub)
    else:
        subscribing.retry_past_due(there, c.person, c.currency)
    store().checkouts.save(c)


def _of(event: Any) -> e.Checkout | None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return None
    try:
        return store().checkouts.locked(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    c = _of(event)
    if c is not None and c.state == e.WAITING:
        _complete(ctx, c)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    c = _of(event)
    if c is not None and c.state == e.WAITING:
        p = payments.payment(ctx, event.payment) or {}
        c.state, c.detail, c.updated_at = e.FAILED, str(p.get("detail") or "payment_failed")[:200], now()
        store().checkouts.save(c)


LISTENERS = [payment_succeeded, payment_failed]
