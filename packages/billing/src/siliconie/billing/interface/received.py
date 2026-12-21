"""Invoices other places sent this one (``manage``): see them, pay them online, or say how they were paid."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import invoices, paying
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
READ = "billing.received"
PAY = "billing.received.pay"
PERMISSIONS = [READ, PAY]
PAY_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))


@dataclass
class Listing(Page):
    unpaid: bool = False  # only those with something left to pay


@query("billing.received.list", permission=READ, audiences=MANAGE)
def received_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """Invoices sent to the place, newest first."""
    return page_of(ctx, lambda before, limit: invoices.received(ctx, before, limit, unpaid=data.unpaid), data,
                   lambda i: {**shapes.brief(i), "from": shapes.issued_by(i)})


@dataclass
class ById:
    id: UUID


@query("billing.received.show", permission=READ, audiences=MANAGE)
def received_show(ctx: Context, data: ById) -> dict[str, Any]:
    """One of them, with its schedule and payments. Its link stays out: those who may pay it do so here."""
    inv = invoices.of_ours(ctx, data.id)
    s = store()
    return {**shapes.invoice(inv, s.instalments.of(inv.id), s.payments.of(inv.id)), "token": None}


@dataclass
class PayOurs:
    id: UUID
    phone: str = ""  # the mobile number that pays, or for a card the payer's email or phone; empty for a wallet
    amount: str | None = None  # empty: the whole balance
    instalment: UUID | None = None
    network: str = ""
    method: str = ""  # "card", or empty for mobile money
    name: str = ""
    payer: dict[str, str] = field(default_factory=dict)  # for a card: name, email, phone
    return_url: str = ""  # for a card: where the provider's page sends the payer back


@command("billing.received.pay", permission=PAY, audiences=MANAGE, limits=PAY_LIMIT)
def received_pay(ctx: Context, data: PayOurs) -> dict[str, Any]:
    """Pay it, or part of it, one payment at a time. A mobile payer confirms on their phone; a card payer goes to
    ``next_url``. Follow it with ``billing.received.payment``."""
    p, next_url = paying.pay_ours(ctx, data.id, data.phone, amount=data.amount, instalment=data.instalment,
                                  network=data.network, method=data.method, name=data.name, payer=data.payer,
                                  return_url=data.return_url)
    return {**shapes.payment(p), "next_url": next_url or None}


@dataclass
class Status:
    id: UUID
    payment: UUID


@query("billing.received.payment", permission=READ, audiences=MANAGE)
def received_payment(ctx: Context, data: Status) -> dict[str, Any]:
    """How a payment went."""
    return shapes.payment(paying.our_status(ctx, data.id, data.payment))


@dataclass
class Report:
    id: UUID
    method: str  # bank_transfer, cash, mobile_money, cheque, card_terminal or other
    amount: str | None = None  # empty: the whole balance
    instalment: UUID | None = None
    reference: str = ""  # such as the bank's transaction number
    note: str = ""


@command("billing.received.report", permission=PAY, audiences=MANAGE, limits=PAY_LIMIT)
def received_report(ctx: Context, data: Report) -> dict[str, Any]:
    """Tell the sender it was paid, such as by bank transfer. It counts once they confirm it."""
    return shapes.payment(paying.report(ctx, data.id, data.amount, data.method, instalment=data.instalment,
                                        reference=data.reference, note=data.note, for_place=True))


OPERATIONS = [received_list, received_show, received_pay, received_payment, received_report]
