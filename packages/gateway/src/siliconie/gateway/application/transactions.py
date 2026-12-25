"""Money an outside system takes, sends or gives back through a place.

The client is the caller: a service account of the place, with an API key. Every request carries the client's own
``reference``; asking again with a reference already used answers the first transaction instead of moving money
twice. The payment carries the purpose ``gateway.payment`` and the transaction's id as its reference.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id
from siliconie.payments.interface import api as payments

from ..domain import rules
from ..domain.entities import COLLECT, PAY_OUT, REFUND, Transaction
from .ports import now, refusals, store

PURPOSE = "gateway.payment"


def view(ctx: Context, t: Transaction) -> tuple[Transaction, dict[str, Any] | None]:
    return t, (payments.payment(ctx, t.payment_id) if t.payment_id else None)


def _existing(ctx: Context, kind: str, reference: str) -> Transaction | None:
    with refusals():
        reference = rules.clean_reference(reference)
    found = store().transactions.by_reference(ctx.container.id, ctx.actor.id, reference)
    if found is not None and found.kind != kind:
        raise Conflict(code="reference_taken")
    return found


def testing(ctx: Context) -> bool:
    """Whether the caller is a test client."""
    found = store().clients.get(ctx.container.id, ctx.actor.id)
    return bool(found and found.test)


def _new(ctx: Context, kind: str, reference: str) -> Transaction:
    t = Transaction(id=new_id(), container_id=ctx.container.id, client_id=ctx.actor.id, kind=kind,
                    reference=rules.clean_reference(reference), created_at=now(), test=testing(ctx))
    store().transactions.add(t)
    return t


def _started(ctx: Context, t: Transaction, payment: dict[str, Any]):
    t.payment_id = UUID(str(payment["id"]))
    store().transactions.save(t)
    return t, payment


def collect(ctx: Context, reference: str, amount: Any, phone: str, *, network: str = "", currency: str = "",
            description: str = "", method: str = "mobile_money", email: str = "",
            payer: dict[str, Any] | None = None, return_url: str = ""):
    """By mobile money, a prompt on ``phone``. By card, the answer's ``next_url`` is the checkout page to send the
    payer to; ``email`` (or ``phone``) says who pays, ``payer`` what the page may need (name, address...), and
    ``return_url`` where it sends them back."""
    found = _existing(ctx, COLLECT, reference)
    if found is not None:
        return view(ctx, found)
    with refusals():
        method = rules.method(method)
        back = rules.return_url(return_url) if method == "card" else ""
    account = (email or phone) if method == "card" else phone
    who = {k: str(v) for k, v in (payer or {}).items() if v not in (None, "")}
    if method == "card":
        for key, value in (("email", email), ("phone", phone)):
            if value:
                who.setdefault(key, value)
    t = _new(ctx, COLLECT, reference)
    return _started(ctx, t, payments.collect(ctx, amount, account, purpose=PURPOSE, reference=str(t.id),
                                             network=network if method == "mobile_money" else "", method=method,
                                             currency=currency, description=description, payer=who or None,
                                             return_url=back, test=t.test))


def methods(ctx: Context, currency: str = "") -> list[str]:
    """How a payer can pay the place now, as the caller is set up (test or live)."""
    return payments.methods(ctx, currency or str(ctx.settings("payments.currency") or "TZS"), testing(ctx))


def pay_out(ctx: Context, reference: str, amount: Any, phone: str, *, name: str = "", network: str = "",
            currency: str = "", description: str = ""):
    found = _existing(ctx, PAY_OUT, reference)
    if found is not None:
        return view(ctx, found)
    t = _new(ctx, PAY_OUT, reference)
    return _started(ctx, t, payments.pay_out(ctx, amount, phone, purpose=PURPOSE, reference=str(t.id),
                                             network=network, name=name, currency=currency,
                                             description=description, test=t.test))


def mine(ctx: Context, reference: str) -> Transaction:
    """The caller's transaction with this reference."""
    with refusals():
        reference = rules.clean_reference(reference)
    found = store().transactions.by_reference(ctx.container.id, ctx.actor.id, reference)
    if found is None:
        raise NotFound(code="transaction_not_found")
    return found


def refund(ctx: Context, reference: str, of: str, amount: Any = None, description: str = ""):
    """Give back part or all of what the caller's collection ``of`` took."""
    found = _existing(ctx, REFUND, reference)
    if found is not None:
        return view(ctx, found)
    original = mine(ctx, of)
    if original.kind != COLLECT or original.payment_id is None:
        raise Conflict(code="not_a_collection")
    t = _new(ctx, REFUND, reference)
    return _started(ctx, t, payments.refund(ctx, original.payment_id, amount, description))


def check(ctx: Context, reference: str):
    """Ask the provider again how the caller's transaction stands."""
    t = mine(ctx, reference)
    if t.payment_id is not None:
        payments.check(ctx, t.payment_id)
    return view(ctx, t)


def get(ctx: Context, transaction_id: UUID) -> Transaction:
    found = store().transactions.get(transaction_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="transaction_not_found")
    return found


def page(ctx: Context, before: str | None, limit: int, client: UUID | None = None,
         test: bool | None = None) -> list[Transaction]:
    return store().transactions.page(ctx.container.id, before, limit, client_id=client, test=test)
