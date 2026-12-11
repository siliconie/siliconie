"""Money in, out and back.

Money that already moved, such as cash taken at the counter, is *recorded*: an entry between the account it
landed in or left from and the account it is for. Money that moves through payments is *asked for*: finance
remembers the account it is for in a request, and books it when the payment succeeds (see ``booking``).
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, new_id
from siliconie.payments.interface import api as payments

from ..domain import rules
from ..domain.entities import (ASSET, COLLECT, EQUITY, EXPENSE, INCOME, LIABILITY, PAY_OUT, REFUND, REFUNDS,
                               Entry, Line, Request)
from . import books, entries
from .ports import now, refusals, store

PURPOSE = "finance.money"


def _kinds(ctx: Context, account_id: UUID, field: str, allowed: tuple[str, ...]):
    a = books.account(ctx, account_id)
    if a.type not in allowed or not a.active:
        raise Invalid(fields={field: "wrong_account_type"})
    return a


def record_in(ctx: Context, value: Any, into: UUID, source: UUID, memo: str = "", on: date | None = None) -> Entry:
    """Money that came in: it lands in ``into`` (cash, bank…) and comes from ``source`` (sales, other income…)."""
    with refusals():
        amount = rules.amount(value)
    money, other = _kinds(ctx, into, "into", (ASSET,)), books.account(ctx, source)
    return entries.post(ctx, [Line(money.id, debit=amount), Line(other.id, credit=amount)], memo, on)


def record_out(ctx: Context, value: Any, out_of: UUID, to: UUID, memo: str = "", on: date | None = None) -> Entry:
    """Money that went out: it leaves ``out_of`` and goes to ``to`` (an expense, a debt paid…)."""
    with refusals():
        amount = rules.amount(value)
    money, other = _kinds(ctx, out_of, "out_of", (ASSET,)), books.account(ctx, to)
    return entries.post(ctx, [Line(other.id, debit=amount), Line(money.id, credit=amount)], memo, on)


def _request(ctx: Context, kind: str, account_id: UUID, memo: str) -> Request:
    with refusals():
        memo = rules.clean_memo(memo)
    books.ensure(ctx)
    r = Request(id=new_id(), container_id=ctx.container.id, kind=kind, account_id=account_id, memo=memo,
                created_by=ctx.actor.id if ctx.actor.kind == "person" else None, created_at=now())
    store().requests.add(r)
    return r


def _sent(r: Request, payment: dict[str, Any]) -> dict[str, Any]:
    r.payment_id = UUID(str(payment["id"]))
    if payment["status"] == "failed":
        r.status = "failed"
    store().requests.save(r)
    return {"request": r, "payment": payment}


def _currency(ctx: Context) -> str:
    return books.ensure(ctx).currency


def collect(ctx: Context, value: Any, phone: str, source: UUID, *, network: str = "", memo: str = "",
            method: str = "mobile_money") -> dict[str, Any]:
    """Ask someone to pay, booked to ``source`` (sales, other income…) once they do."""
    _kinds(ctx, source, "account", (INCOME, LIABILITY, EQUITY, ASSET))
    r = _request(ctx, COLLECT, source, memo)
    return _sent(r, payments.collect(ctx, value, phone, purpose=PURPOSE, reference=str(r.id), network=network,
                                     method=method, currency=_currency(ctx), description=memo))


def pay_out(ctx: Context, value: Any, phone: str, to: UUID, *, network: str = "", name: str = "", memo: str = "",
            method: str = "mobile_money") -> dict[str, Any]:
    """Send money to someone, booked to ``to`` (an expense, a debt paid…) once it is sent."""
    _kinds(ctx, to, "account", (EXPENSE, LIABILITY, EQUITY, ASSET))
    r = _request(ctx, PAY_OUT, to, memo)
    return _sent(r, payments.pay_out(ctx, value, phone, purpose=PURPOSE, reference=str(r.id), network=network,
                                     name=name, method=method, currency=_currency(ctx), description=memo))


def refund(ctx: Context, payment_id: UUID, value: Any = None, account: UUID | None = None,
           memo: str = "") -> dict[str, Any]:
    """Give back part or all of a payment this place received, booked to ``account`` (refunds given unless
    another is chosen)."""
    to = books.account(ctx, account) if account else books.by_role(ctx, REFUNDS)
    r = _request(ctx, REFUND, to.id, memo)
    return _sent(r, payments.refund(ctx, payment_id, value, memo))


def page(ctx: Context, before: str | None, limit: int) -> list[Request]:
    return store().requests.page(ctx.container.id, before, limit)

