"""A person's credit with a place: money they paid it for its plans, not yet charged.

The money itself is the place's from the moment it is paid; credit is what the place owes the person in plans.
Every change is an entry with a ``reference``, kept once, so a charge for one period, a top-up or a gift cannot
count twice. Changes happen with the balance locked.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from siliconie.kernel import new_id

from ..domain import entities as e
from .ports import now, store


def balance(container_id: UUID, person: UUID, currency: str) -> Decimal:
    return store().credit.balance(container_id, person, currency)


def add(container_id: UUID, person: UUID, currency: str, amount: Decimal, kind: str, reference: str, *,
        note: str = "", subscription_id: UUID | None = None) -> bool:
    """Add to someone's credit, once per ``reference``. Answers whether it was added now."""
    have = store().credit.locked(container_id, person, currency)
    if store().credit.has(container_id, reference):
        return False
    store().credit.book(e.Entry(id=new_id(), container_id=container_id, person=person, currency=currency,
                                amount=amount, kind=kind, reference=reference, note=note,
                                subscription_id=subscription_id, created_at=now()), have + amount)
    return True


def take(sub: e.Subscription, plan: e.Plan, period_start: datetime | None, reference: str) -> bool:
    """Charge a subscription's period from its subscriber's credit. Answers False when the credit falls short; a
    charge already made for ``reference`` answers True and takes nothing more."""
    have = store().credit.locked(sub.container_id, sub.subscriber, sub.currency)
    if store().credit.has(sub.container_id, reference):
        return True
    if have < plan.price:
        return False
    store().credit.book(e.Entry(id=new_id(), container_id=sub.container_id, person=sub.subscriber,
                                currency=sub.currency, amount=-plan.price, kind=e.CHARGE, reference=reference,
                                subscription_id=sub.id, plan_id=plan.id, period_start=period_start,
                                note=plan.name, created_at=now()), have - plan.price)
    return True
