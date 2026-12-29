"""Subscriptions' life: starting one, its periods and their charges, and its end.

A subscription starts in a trial (once per person and plan), or with its first period charged from the
subscriber's credit; a free plan and one given by a code charge nothing. When a period ends, a job charges the
next one. A charge the credit cannot cover makes the subscription past due, and it is tried again after
``subscriptions.retry_days``, or sooner for a plan with a shorter period in days; after ``subscriptions.max_failures`` failures in a row it is canceled. When the
subscription knows the mobile number that paid it, the subscriber is also asked on it to pay what is missing.

Periods follow the calendar: a monthly plan started on 31 January next charges on the last day of February. Each
charge names its subscription and period, so a job that runs twice charges once.
"""
from __future__ import annotations

import logging
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import credit
from .events import PaymentFailed, SubscriptionCanceled, SubscriptionRenewed, SubscriptionStarted
from .ports import now, store

log = logging.getLogger("siliconie.subscriptions")

RENEW = "subscriptions.subscription.renew"


def _reference(sub: e.Subscription, period_start: datetime) -> str:
    return f"charge:{sub.id}:{period_start.isoformat()}"


def schedule(sub: e.Subscription) -> None:
    if sub.status in e.LIVE and sub.next_billing_at is not None:
        jobs.schedule(RENEW, {"id": str(sub.id)}, container=sub.container_id, at=sub.next_billing_at,
                      key=f"subscriptions:renew:{sub.id}:{int(sub.next_billing_at.timestamp())}", max_attempts=5)


def settings(there: Context) -> tuple[int, int, bool]:
    s = there.settings
    return (int(s("subscriptions.retry_days")), int(s("subscriptions.max_failures")),
            bool(s("subscriptions.ask_to_pay")))


def start(there: Context, person: UUID, plan: e.Plan, *, source: str = "checkout", phone: str = "",
          network: str = "", ends_on=None) -> e.Subscription:
    """Subscribe ``person`` to ``plan`` in ``there``, the plan's place. Refused with ``already_subscribed``,
    ``plan_archived``, or ``not_enough_credit`` when the first period is due and the credit cannot pay it."""
    if plan.status != e.ACTIVE:
        raise Refused("plan_archived")
    if store().subscriptions.live_for(person, plan.id) is not None:
        raise Refused("already_subscribed")
    at = now()
    sub = e.Subscription(id=new_id(), container_id=plan.container_id, plan_id=plan.id, subscriber=person,
                         currency=plan.currency, source=source, period_start=at, pay_phone=phone,
                         pay_network=network, created_at=at, updated_at=at)
    charged = Decimal("0.00")
    if source == "code":
        sub.status, sub.ends_on, sub.cancel_at_period_end = e.LIVE_ACTIVE, ends_on, True
        sub.period_end = datetime.combine(ends_on + timedelta(days=1), time(0), tzinfo=timezone.utc)
    elif plan.free:
        sub.status, sub.source, sub.period_end = e.LIVE_ACTIVE, "free", rules.period_after(plan, at)
    elif plan.trial_days and not store().subscriptions.ever(person, plan.id):
        sub.status, sub.period_end = e.TRIALING, at + timedelta(days=plan.trial_days)
    else:
        if not credit.take(sub, plan, at, _reference(sub, at)):
            raise Refused("not_enough_credit")
        sub.status, sub.period_end, charged = e.LIVE_ACTIVE, rules.period_after(plan, at), plan.price
    sub.next_billing_at = sub.period_end
    store().subscriptions.add(sub)
    for p in store().parameters.of_plan(plan.id):
        store().usages.add(rules.snapshot(p, new_id(), sub.id, sub.period_start))
    schedule(sub)
    there.emit(SubscriptionStarted(subscription=sub.id, plan=plan.id, plan_name=plan.name,
                                   container=plan.container_id, subscriber=person, status=sub.status,
                                   amount=str(charged), currency=plan.currency,
                                   period_end=sub.period_end.isoformat(), source=sub.source))
    return sub


def renew(there: Context, subscription_id: UUID) -> str:
    """The job at a period's end: charge the next period, or end the subscription. Answers what happened:
    succeeded, failed, canceled, skipped or not_due."""
    sub = store().subscriptions.locked(subscription_id)
    if sub is None or sub.status == e.CANCELED:
        return "skipped"
    if sub.next_billing_at is not None and sub.next_billing_at > now() + timedelta(minutes=1):
        return "not_due"  # moved later since this job was scheduled
    return bill(there, sub)


def bill(there: Context, sub: e.Subscription) -> str:
    """Charge the period after the subscription's paid one. ``sub`` must be locked."""
    plan = store().plans.get(sub.plan_id)
    if sub.cancel_at_period_end:
        cancel(there, sub, "period_end")
        return "canceled"
    start_at = sub.period_end or now()
    if plan.free or credit.take(sub, plan, start_at, _reference(sub, start_at)):
        sub.status, sub.failed_count = e.LIVE_ACTIVE, 0
        sub.period_start, sub.period_end = start_at, rules.period_after(plan, start_at)
        sub.next_billing_at, sub.updated_at = sub.period_end, now()
        store().subscriptions.save(sub)
        schedule(sub)
        there.emit(SubscriptionRenewed(subscription=sub.id, plan=plan.id, plan_name=plan.name,
                                       container=sub.container_id, subscriber=sub.subscriber,
                                       amount=str(Decimal("0.00") if plan.free else plan.price),
                                       currency=sub.currency, period_end=sub.period_end.isoformat()))
        return "succeeded"
    retry_days, most, ask = settings(there)
    sub.failed_count += 1
    last = sub.failed_count >= most
    retry_at = None if last else now() + rules.retry_after(plan, retry_days)
    there.emit(PaymentFailed(subscription=sub.id, plan=plan.id, plan_name=plan.name, container=sub.container_id,
                             subscriber=sub.subscriber, amount=str(plan.price), currency=sub.currency,
                             failed_count=sub.failed_count, max_failures=most, will_cancel=last,
                             retry_at=retry_at.isoformat() if retry_at else ""))
    if last:
        cancel(there, sub, "payment_failed")
        return "canceled"
    sub.status, sub.next_billing_at, sub.updated_at = e.PAST_DUE, retry_at, now()
    store().subscriptions.save(sub)
    schedule(sub)
    if ask and sub.pay_phone:
        from . import checkout

        checkout.ask_again(there, sub, plan)
    return "failed"


def pay_due(there: Context, sub: e.Subscription) -> str:
    """Charge a past-due subscription now, such as after its subscriber added credit."""
    if sub.status != e.PAST_DUE:
        return "skipped"
    return bill(there, sub)


def retry_past_due(there: Context, person: UUID, currency: str) -> None:
    """After credit was added: charge what is past due of the person's subscriptions in the place."""
    for found in store().subscriptions.past_due(there.container.id, person, currency):
        sub = store().subscriptions.locked(found.id)
        if sub is not None:
            pay_due(there, sub)


def cancel(there: Context, sub: e.Subscription, reason: str, by: UUID | None = None) -> e.Subscription:
    if sub.status == e.CANCELED:
        raise Refused("subscription_canceled")
    at = now()
    sub.status, sub.canceled_at, sub.cancel_reason, sub.next_billing_at, sub.updated_at = (
        e.CANCELED, at, reason, None, at)
    store().subscriptions.save(sub)
    plan = store().plans.get(sub.plan_id)
    there.emit(SubscriptionCanceled(subscription=sub.id, plan=sub.plan_id, plan_name=plan.name if plan else "",
                                    container=sub.container_id, subscriber=sub.subscriber, reason=reason, by=by))
    return sub


def at_period_end(sub: e.Subscription, flag: bool) -> e.Subscription:
    """End the subscription when its paid period does, or take that back."""
    if sub.status == e.CANCELED:
        raise Refused("subscription_canceled")
    if sub.source == "code" and not flag:
        raise Refused("code_subscription_ends")
    sub.cancel_at_period_end, sub.updated_at = flag, now()
    store().subscriptions.save(sub)
    return sub


def grant_days(sub: e.Subscription, days: int) -> e.Subscription:
    """Give more time without charge: a later period end, or for one past due, a later next try."""
    if sub.status == e.CANCELED:
        raise Refused("subscription_canceled")
    delta = timedelta(days=days)
    if sub.status == e.PAST_DUE:
        sub.next_billing_at, sub.failed_count = now() + delta, 0
    else:
        sub.period_end = (sub.period_end or now()) + delta
        sub.next_billing_at = sub.period_end
    sub.updated_at = now()
    store().subscriptions.save(sub)
    schedule(sub)
    return sub
