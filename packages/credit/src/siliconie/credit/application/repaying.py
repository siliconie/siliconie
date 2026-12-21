"""Paying back online, through payments, with the purpose ``credit.repay``. A repayment counts only once payments says
the money came. When it is given back later, they owe it again."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.finance.interface import api as finance
from siliconie.kernel import Context, NotEntitled, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import customers, ledger
from .events import RepaymentSettled
from .ports import as_uuid, entitled, now, person_of, store

PURPOSE = "credit.repay"
OVER = ("failed", "expired")  # a payment in one of these is waited for no more


def _still_waiting(ctx: Context, customer_id: UUID) -> Decimal:
    """What is asked for already and may still come, so that a second tap does not ask twice. A payment nobody
    answered for is not waited for, though it still counts if it comes after all."""
    out = e.ZERO
    for r in store().repayments.waiting(customer_id):
        found = payments.payment(ctx, r.payment_id) if r.payment_id else None
        if found is not None and found["status"] not in OVER:
            out += r.amount
    return out


def ask(ctx: Context, customer_id: Any, value: Any, phone: str, network: str = "", *, by: UUID | None = None
        ) -> e.Repayment:
    """Ask for the money on a phone. ``ctx`` is in the customer's place. No amount means all they owe; no phone, the
    one the place has for them."""
    c = customers.get(ctx, customer_id, lock=True)
    left = max(c.balance, e.ZERO) - _still_waiting(ctx, c.id)
    if c.balance > 0 and left <= 0:
        raise Refused("credit_payment_waiting")
    amount = left if value in (None, "") else rules.amount(value)
    if amount <= 0 or amount > left:
        raise Refused("credit_more_than_owed")
    number = rules.phone(phone) or c.phone
    if not number:
        raise Refused("credit_phone_needed")
    r = e.Repayment(id=new_id(), container_id=c.container_id, customer_id=c.id, amount=amount,
                    currency=finance.currency(ctx), asked_by=by or person_of(ctx), created_at=now(), updated_at=now())
    store().repayments.add(r)
    paid = payments.collect(ctx, amount, number, purpose=PURPOSE, reference=str(r.id), network=network,
                            currency=r.currency, description="Repayment", person=c.person_id)
    r.payment_id = UUID(str(paid["id"]))
    store().repayments.save(r)
    return r


def get(ctx: Context, repayment_id: Any) -> e.Repayment:
    found = store().repayments.get(as_uuid(repayment_id, "no_such_repayment"))
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_repayment")
    return found


def refund(ctx: Context, movement_id: Any, value: Any, reason: Any) -> dict[str, Any]:
    """Give back part or all of a repayment made online. They owe it again once the money has gone."""
    found = store().movements.get(as_uuid(movement_id, "no_such_movement"))
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_movement")
    if found.kind != e.PAYMENT or found.payment_id is None:
        raise Refused("credit_not_online")
    return payments.refund(ctx, found.payment_id, None if value in (None, "") else rules.amount(value),
                           rules.text(reason, "reason", 100, required=True))


# -- the customer themself -------------------------------------------------------------------------------------------
def of_mine(ctx: Context, customer_id: Any) -> e.Customer:
    found = store().customers.get(as_uuid(customer_id, "no_such_customer"))
    if found is None or found.person_id is None or found.person_id != ctx.actor.id:
        raise Refused("no_such_customer")
    return found


def mine(ctx: Context, after: str | None, limit: int) -> list[e.Customer]:
    return store().customers.of_person(ctx.actor.id, after, limit)


def pay_mine(ctx: Context, customer_id: Any, value: Any, phone: str, network: str, operation: str) -> e.Repayment:
    c = of_mine(ctx, customer_id)
    with system_context(c.container_id) as there:
        if not entitled(there, operation):
            raise NotEntitled()
        return ask(there, c.id, value, phone, network, by=ctx.actor.id)


def repayment_of_mine(ctx: Context, repayment_id: Any) -> e.Repayment:
    found = store().repayments.get(as_uuid(repayment_id, "no_such_repayment"))
    if found is None:
        raise Refused("no_such_repayment")
    of_mine(ctx, found.customer_id)
    return found


def leave(ctx: Context, customer_id: Any) -> None:
    """The person says this is not them, or wants no part in it. What is owed stays with the place."""
    c = store().customers.locked(of_mine(ctx, customer_id).id)
    if c.person_id == ctx.actor.id:
        c.person_id, c.updated_at = None, now()
        store().customers.save(c)


# -- what became of it ------------------------------------------------------------------------------------------------
def _of(event: Any) -> e.Repayment | None:
    if event.purpose != PURPOSE:
        return None
    try:
        return store().repayments.get(UUID(event.reference))
    except ValueError:
        return None


def _settled(ctx: Context, r: e.Repayment, status: str, failure: str = "") -> None:
    r.status, r.failure, r.updated_at = status, failure[:300], now()
    store().repayments.save(r)
    ctx.emit(RepaymentSettled(repayment=r.id, container=r.container_id, customer=r.customer_id, amount=str(r.amount),
                              currency=r.currency, status=status, asked_by=r.asked_by))


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    r = _of(event)
    if r is None or event.kind not in ("charge", "refund"):
        return
    with system_context(r.container_id) as there:
        c = customers.get(there, r.customer_id, lock=True)
        if store().movements.by_payment(event.payment) is not None:
            return  # events come at least once
        amount = rules.amount(event.amount)
        if event.kind == "refund":
            ledger.move(there, c, e.REFUND, amount, payment_id=event.payment, method=event.method)
            return
        ledger.move(there, c, e.PAYMENT, -amount, payment_id=event.payment, method=event.method)
        _settled(there, store().repayments.get(r.id), e.PAID)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    r = _of(event)
    if r is None or event.kind != "charge" or r.status != e.WAITING:
        return
    with system_context(r.container_id) as there:
        found = payments.payment(there, event.payment) or {}
        _settled(there, r, e.FAILED, found.get("detail") or "")


LISTENERS = [payment_succeeded, payment_failed]
