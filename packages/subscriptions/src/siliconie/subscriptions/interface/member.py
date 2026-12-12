"""Subscriptions for the people who subscribe, at the platform's root (``member``): the plans a place offers them,
subscribing and paying, their own subscriptions and credit, codes, and Pay For Me for a plan. Plans and
subscriptions are found by id, whatever place they are in."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, NotFound, command, query

from ..application import checkout, codes, plans, pfm, subscribing, usage
from ..application.checkout import Pay, person_of
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
SUBSCRIBE = "subscriptions.subscribe"
PAY_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))
CODE_LIMIT = (Limit(10, 60, per="actor"), Limit(30, 3600, per="actor"))


@dataclass
class Place:
    place: UUID


@query("subscriptions.catalog.show", permission=SUBSCRIBE, audiences=MEMBER)
def catalog(ctx: Context, data: Place) -> dict[str, Any]:
    """The plans a place offers you, by category, with what each gives: its public plans, and its members' plans
    when you are a member."""
    found = plans.catalogue(data.place, person_of(ctx))
    params = found["parameters"]
    mine = {s.plan_id: s for s in store().subscriptions.of_person(ctx.actor.id, data.place) if s.grants_access}
    return {"categories": [shapes.category(c) for c in found["categories"]],
            "plans": [{**shapes.plan(p, params[p.id]), "subscribed": p.id in mine,
                       "trial_available": p.trial_days > 0 and not store().subscriptions.ever(ctx.actor.id, p.id)}
                      for p in found["plans"]]}


@dataclass
class Subscribe:
    plan: UUID
    phone: str = ""  # the mobile number that pays, or for a card the payer's email or phone; not needed when
    #                  nothing is to be paid (a trial, a free plan, or enough credit)
    network: str = ""
    method: str = ""  # "card", or empty for mobile money
    payer: dict = field(default_factory=dict)  # for a card: name, email, phone, address, city, region, country
    return_url: str = ""
    use_credit: bool = True  # false: pay the whole price, leaving your credit for later


def _pay(data: Any) -> Pay:
    return Pay(phone=data.phone, network=data.network, method=data.method, payer=data.payer,
               return_url=data.return_url)


@command("subscriptions.subscribe", permission=SUBSCRIBE, audiences=MEMBER, limits=PAY_LIMIT)
def subscribe(ctx: Context, data: Subscribe) -> dict[str, Any]:
    """Subscribe to a plan. A trial, a free plan, or enough credit subscribes at once (``status`` done);
    otherwise you are asked to pay what your credit lacks, and subscribed once it is paid: follow the checkout
    with ``subscriptions.checkout.show``. A card payment is made at the payment's ``next_url``."""
    return shapes.checkout(checkout.subscribe(ctx, data.plan, _pay(data), data.use_credit))


@dataclass
class PayDue:
    subscription: UUID
    phone: str = ""
    network: str = ""
    method: str = ""
    payer: dict = field(default_factory=dict)
    return_url: str = ""
    use_credit: bool = True


@command("subscriptions.pay", permission=SUBSCRIBE, audiences=MEMBER, limits=PAY_LIMIT)
def pay(ctx: Context, data: PayDue) -> dict[str, Any]:
    """Pay what is due on your past-due subscription, so it goes on."""
    return shapes.checkout(checkout.pay_due(ctx, data.subscription, _pay(data), data.use_credit))


@dataclass
class TopUp:
    place: UUID
    amount: str
    phone: str
    currency: str = ""  # empty: the place's payments.currency
    network: str = ""
    method: str = ""
    payer: dict = field(default_factory=dict)
    return_url: str = ""


@command("subscriptions.credit.add", permission=SUBSCRIBE, audiences=MEMBER, limits=PAY_LIMIT)
def credit_add(ctx: Context, data: TopUp) -> dict[str, Any]:
    """Add credit with a place, for its plans. Anything past due there is charged from it once it is paid."""
    return shapes.checkout(checkout.top_up(ctx, data.place, data.amount, _pay(data), data.currency))


@dataclass
class CheckoutId:
    id: UUID
    check: bool = False  # ask the payment provider now how the payment went


@query("subscriptions.checkout.show", permission=SUBSCRIBE, audiences=MEMBER)
def checkout_show(ctx: Context, data: CheckoutId) -> dict[str, Any]:
    """How your checkout went: waiting for the payment, done, or failed (``detail`` says why)."""
    return shapes.checkout(checkout.mine(ctx, data.id, data.check))


def _mine(ctx: Context, subscription_id: UUID) -> e.Subscription:
    sub = store().subscriptions.get(subscription_id)
    if sub is None or sub.subscriber != person_of(ctx):
        raise NotFound(code="subscription_not_found")
    return sub


@query("subscriptions.mine", permission=SUBSCRIBE, audiences=MEMBER)
def mine(ctx: Context) -> dict[str, Any]:
    """Your subscriptions in every place, newest first, with what each gives and has used, and your credit."""
    subs = store().subscriptions.of_person(person_of(ctx))
    found: dict[UUID, e.Plan | None] = {}
    out = []
    for s in subs:
        if s.plan_id not in found:
            found[s.plan_id] = store().plans.get(s.plan_id)
        out.append({**shapes.subscription(s), "plan": shapes.plan_brief(found[s.plan_id]),
                    "usage": [shapes.usage(u) for u in usage.of(s)]})
    return {"subscriptions": out,
            "credit": [{"place": p, "currency": c, "balance": shapes.money(b)}
                       for p, c, b in store().credit.balances_of(ctx.actor.id) if b]}


@dataclass
class Mine:
    subscription: UUID


@query("subscriptions.usage.show", permission=SUBSCRIBE, audiences=MEMBER)
def usage_show(ctx: Context, data: Mine) -> dict[str, Any]:
    """What one of your subscriptions gives, and what of it you used this period."""
    sub = _mine(ctx, data.subscription)
    return {"subscription": shapes.subscription(sub), "usage": [shapes.usage(u) for u in usage.of(sub)]}


@dataclass
class CancelMine:
    subscription: UUID
    at_period_end: bool = True  # keep it until the paid period ends; false ends it now


@command("subscriptions.cancel", permission=SUBSCRIBE, audiences=MEMBER)
def cancel(ctx: Context, data: CancelMine) -> dict[str, Any]:
    """Cancel your subscription, at the end of its paid period unless you say now. Nothing is given back."""
    from siliconie.kernel.isolation import system_context

    sub = _mine(ctx, data.subscription)
    with system_context(sub.container_id) as there, refusals():
        locked = store().subscriptions.locked(sub.id)
        if data.at_period_end:
            subscribing.at_period_end(locked, True)
        else:
            subscribing.cancel(there, locked, "by_subscriber", ctx.actor.id)
    return shapes.subscription(store().subscriptions.get(sub.id))


@command("subscriptions.resume", permission=SUBSCRIBE, audiences=MEMBER)
def resume(ctx: Context, data: Mine) -> dict[str, Any]:
    """Keep your subscription after all: take back ending it at the period's end."""
    sub = _mine(ctx, data.subscription)
    with refusals():
        subscribing.at_period_end(store().subscriptions.locked(sub.id), False)
    return shapes.subscription(store().subscriptions.get(sub.id))


@dataclass
class Credit(Place):
    currency: str = ""


@query("subscriptions.credit.history", permission=SUBSCRIBE, audiences=MEMBER)
def credit_history(ctx: Context, data: Credit) -> dict[str, Any]:
    """Your credit with a place, and its last 100 changes."""
    person = person_of(ctx)
    entries = store().credit.entries(data.place, None, 100, person=person, currency=data.currency or None)
    balances = [(c, b) for p, c, b in store().credit.balances_of(person) if p == data.place]
    return {"balances": [{"currency": c, "balance": shapes.money(b)} for c, b in balances],
            "entries": [shapes.entry(x) for x in entries]}


@dataclass
class CodeText:
    code: str


@query("subscriptions.code.preview", permission=SUBSCRIBE, audiences=MEMBER, limits=CODE_LIMIT)
def code_preview(ctx: Context, data: CodeText) -> dict[str, Any]:
    """What a code gives, and whether you may redeem it (``reason`` says why not)."""
    found = codes.preview(ctx, data.code)
    return {**found, "plan": shapes.plan_brief(found["plan"]), "reason": found["reason"] or None}


@command("subscriptions.code.redeem", permission=SUBSCRIBE, audiences=MEMBER, limits=CODE_LIMIT)
def code_redeem(ctx: Context, data: CodeText) -> dict[str, Any]:
    """Get the plan a code gives, until the code's end, without charge."""
    return shapes.subscription(codes.redeem(ctx, data.code))


@dataclass
class Ask:
    plan: UUID
    message: str = ""  # your note on the request's page


@command("subscriptions.pfm.ask", permission=SUBSCRIBE, audiences=MEMBER, limits=PAY_LIMIT)
def pfm_ask(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask others to pay a plan for you with Pay For Me. Share the request's address; once it is paid you are
    subscribed. The place must take Pay For Me."""
    return pfm.ask(ctx, data.plan, data.message)


OPERATIONS = [catalog, subscribe, pay, credit_add, checkout_show, mine, usage_show, cancel, resume, credit_history,
              code_preview, code_redeem, pfm_ask]
PERMISSIONS = [SUBSCRIBE]
