"""Credit at a place (the ``manage`` audience): its customers, what each owes, and what changes it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.finance.interface import api as finance
from siliconie.kernel import Context, Forbidden, Limit, Page, allowed, command, page_of, query

from ..application import customers, ledger, repaying
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
READ = "credit.read"
CUSTOMERS = "credit.customers"
CHARGE = "credit.charge"
RECORD = "credit.record"
COLLECT = "credit.collect"
LIMITS = "credit.limits"
CORRECT = "credit.correct"
PERMISSIONS = [READ, CUSTOMERS, CHARGE, RECORD, COLLECT, LIMITS, CORRECT]
COLLECT_LIMIT = (Limit(20, 60, per="actor"), Limit(200, 3600, per="actor"))


def _customer(ctx: Context, c: Any) -> dict[str, Any]:
    return shapes.customer(c, finance.currency(ctx))


# Customers -------------------------------------------------------------------------------------------------------

@dataclass
class Customers(Page):
    search: str = ""  # part of a name, or three digits or more of a phone number
    closed: bool = False


@query("credit.customer.list", permission=READ, audiences=MANAGE)
def customer_list(ctx: Context, data: Customers) -> dict[str, Any]:
    """The place's customers, oldest first."""
    currency = finance.currency(ctx)
    return page_of(ctx, lambda after, limit: customers.listed(ctx, data.search, data.closed, after, limit), data,
                   lambda c: shapes.customer(c, currency))


@dataclass
class One:
    id: UUID


@query("credit.customer.show", permission=READ, audiences=MANAGE)
def customer_show(ctx: Context, data: One) -> dict[str, Any]:
    """A customer, with what they owe and may still take."""
    with refusals():
        return _customer(ctx, customers.get(ctx, data.id))


@dataclass
class NewCustomer:
    name: str
    phone: str = ""
    email: str = ""
    notes: str = ""  # for staff; the customer never sees it
    handle: str = ""  # their handle on the platform, so that they see what they owe
    limit: str = "0"  # the most they may owe; giving one needs credit.limits


@command("credit.customer.create", permission=CUSTOMERS, audiences=MANAGE)
def customer_create(ctx: Context, data: NewCustomer) -> dict[str, Any]:
    """Add a customer. They take nothing on credit until they have a limit."""
    with refusals():
        given = {"name": data.name, "phone": data.phone, "email": data.email, "notes": data.notes}
        made = customers.create(ctx, given, handle=data.handle, limit=data.limit)
        if made.limit > 0 and not allowed(ctx, LIMITS):
            raise Forbidden()
        return _customer(ctx, made)


@dataclass
class CustomerChange:
    id: UUID
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None
    handle: str | None = None  # empty: unlink the person


@command("credit.customer.update", permission=CUSTOMERS, audiences=MANAGE)
def customer_update(ctx: Context, data: CustomerChange) -> dict[str, Any]:
    """Change who a customer is. What is left out stays."""
    given = {k: getattr(data, k) for k in ("name", "phone", "email", "notes", "handle") if getattr(data, k) is not None}
    with refusals():
        return _customer(ctx, customers.update(ctx, data.id, given))


@command("credit.customer.deactivate", permission=CUSTOMERS, audiences=MANAGE)
def customer_deactivate(ctx: Context, data: One) -> dict[str, Any]:
    """Not a customer any more. Only when nothing is owed either way. The history stays."""
    with refusals():
        return _customer(ctx, customers.close(ctx, data.id, True))


@command("credit.customer.activate", permission=CUSTOMERS, audiences=MANAGE)
def customer_activate(ctx: Context, data: One) -> dict[str, Any]:
    """A customer again, with the limit they had."""
    with refusals():
        return _customer(ctx, customers.close(ctx, data.id, False))


@dataclass
class NewLimit:
    id: UUID
    limit: str  # 0: no credit


@command("credit.account.limit", permission=LIMITS, audiences=MANAGE)
def account_limit(ctx: Context, data: NewLimit) -> dict[str, Any]:
    """The most a customer may owe. Below what they owe now is fine: they take no more until they are under it."""
    with refusals():
        return _customer(ctx, customers.set_limit(ctx, data.id, data.limit))


@command("credit.account.freeze", permission=LIMITS, audiences=MANAGE)
def account_freeze(ctx: Context, data: One) -> dict[str, Any]:
    """No new credit for now. They can still pay."""
    with refusals():
        return _customer(ctx, customers.freeze(ctx, data.id, True))


@command("credit.account.unfreeze", permission=LIMITS, audiences=MANAGE)
def account_unfreeze(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return _customer(ctx, customers.freeze(ctx, data.id, False))


# What they owe ---------------------------------------------------------------------------------------------------

@dataclass
class Receivables:
    offset: int = 0
    limit: int = 50


@query("credit.receivables", permission=READ, audiences=MANAGE)
def receivables(ctx: Context, data: Receivables) -> dict[str, Any]:
    """Who owes the place, whoever has owed longest first, with the totals."""
    with refusals():
        rows, totals = customers.receivables(ctx, data.offset, data.limit)
    currency = finance.currency(ctx)
    return {"items": [shapes.customer(c, currency) for c in rows], "currency": currency,
            "totals": {**totals, "owed": shapes.money(totals["owed"]),
                       "in_advance": shapes.money(totals["in_advance"])}}


@dataclass
class Statement(Page):
    customer: UUID | None = None


@query("credit.transaction.list", permission=READ, audiences=MANAGE)
def transaction_list(ctx: Context, data: Statement) -> dict[str, Any]:
    """All that changed what a customer owes, newest first."""
    with refusals():
        return page_of(ctx, lambda before, limit: ledger.history(ctx, data.customer, before, limit), data,
                       shapes.movement)


@dataclass
class NewCharge:
    customer: UUID
    amount: str
    note: str = ""  # what they took; the customer sees it
    account: str = ""  # the code of the income account in the books; empty: sales


@command("credit.transaction.charge", permission=CHARGE, audiences=MANAGE)
def transaction_charge(ctx: Context, data: NewCharge) -> dict[str, Any]:
    """They took something on credit. Refused over their limit, or when frozen."""
    with refusals():
        return shapes.movement(ledger.charge(ctx, data.customer, data.amount, data.note, account=data.account))


@dataclass
class NewPayment:
    customer: UUID
    amount: str
    method: str = "cash"  # cash, mobile_money or bank: where the money already is
    note: str = ""
    keep_extra: bool = False  # true: more than they owe is right, and stays as their advance


@command("credit.transaction.payment", permission=RECORD, audiences=MANAGE)
def transaction_payment(ctx: Context, data: NewPayment) -> dict[str, Any]:
    """They paid at the place. To ask for the money on their phone, use ``credit.repayment.ask``."""
    with refusals():
        return shapes.movement(ledger.record(ctx, data.customer, data.amount, data.method, data.note,
                                             keep_extra=data.keep_extra))


@dataclass
class NewAdjustment:
    customer: UUID
    amount: str  # above zero: they owe more; below zero: less, such as "-500.00"
    reason: str  # the customer sees it
    account: str = ""  # the other account in the books; empty: other income, or general expenses for less
    keep_extra: bool = False


@command("credit.transaction.adjust", permission=CORRECT, audiences=MANAGE)
def transaction_adjust(ctx: Context, data: NewAdjustment) -> dict[str, Any]:
    """Put what they owe right, such as giving up on a debt."""
    with refusals():
        return shapes.movement(ledger.adjust(ctx, data.customer, data.amount, data.reason, account=data.account,
                                             keep_extra=data.keep_extra))


@dataclass
class Undo:
    id: UUID
    reason: str


@command("credit.transaction.undo", permission=CORRECT, audiences=MANAGE)
def transaction_undo(ctx: Context, data: Undo) -> dict[str, Any]:
    """Take back something recorded by mistake, here and in the books. Both stay in the history. A payment made online
    is given back with ``credit.repayment.refund``; another package's sale is called off there."""
    with refusals():
        return shapes.movement(ledger.undo(ctx, data.id, data.reason))


# Paying online -----------------------------------------------------------------------------------------------------

@dataclass
class Ask:
    customer: UUID
    amount: str = ""  # empty: all they owe
    phone: str = ""  # empty: the customer's own
    network: str = ""


@command("credit.repayment.ask", permission=COLLECT, audiences=MANAGE, limits=COLLECT_LIMIT)
def repayment_ask(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask the customer to pay on their phone. It counts once the money has come."""
    with refusals():
        return shapes.repayment(repaying.ask(ctx, data.customer, data.amount, data.phone, data.network))


@query("credit.repayment.show", permission=READ, audiences=MANAGE)
def repayment_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.repayment(repaying.get(ctx, data.id))


@dataclass
class GiveBack:
    transaction: UUID  # the payment, as credit.transaction.list shows it
    reason: str
    amount: str = ""  # empty: all of it


@command("credit.repayment.refund", permission=CORRECT, audiences=MANAGE)
def repayment_refund(ctx: Context, data: GiveBack) -> dict[str, Any]:
    """Send back money paid online. They owe it again once it has gone. ``status`` is the refund's."""
    with refusals():
        sent = repaying.refund(ctx, data.transaction, data.amount, data.reason)
    return {"payment": sent["id"], "status": sent["status"], "amount": sent["amount"], "currency": sent["currency"]}


OPERATIONS = [customer_list, customer_show, customer_create, customer_update, customer_deactivate, customer_activate,
              account_limit, account_freeze, account_unfreeze, receivables, transaction_list, transaction_charge,
              transaction_payment, transaction_adjust, transaction_undo, repayment_ask, repayment_show,
              repayment_refund]
