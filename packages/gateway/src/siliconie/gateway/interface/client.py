"""Operations for outside systems (the ``gateway`` audience). A client calls them with the API key of a service
account the place added as a client (``gateway.client.put``), in the place's container. Each names the money by
the client's own ``reference``: asking again with it answers the first transaction, so a client may retry
safely."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import transactions
from . import shapes

GATEWAY = ["gateway"]
READ = "gateway.read"
COLLECT = "gateway.collect"
PAY_OUT = "gateway.pay_out"
REFUND = "gateway.refund"
PERMISSIONS = [READ, COLLECT, PAY_OUT, REFUND]


def _answer(found) -> dict[str, Any]:
    return shapes.for_client(*found)


@dataclass
class Collect:
    reference: str  # yours, such as an order number: up to 100 letters, digits, dots, colons, dashes
    amount: str
    phone: str = ""  # the payer's mobile money number; for a card, their phone if there's no email
    network: str = ""
    currency: str = ""  # empty: the place's
    description: str = ""
    method: str = "mobile_money"  # or card
    email: str = ""  # for a card: the payer's email
    payer: dict[str, Any] = field(default_factory=dict)  # for a card: name, address, city, region, postcode, country
    return_url: str = ""  # for a card: https address the checkout sends the payer back to


@command("gateway.payment.collect", permission=COLLECT, audiences=GATEWAY)
def collect(ctx: Context, data: Collect) -> dict[str, Any]:
    """Ask someone to pay. By mobile money the answer says ``sent`` while they confirm on their phone. By card it
    carries ``next_url``: send the payer there to pay. A callback says how it ended either way."""
    return _answer(transactions.collect(ctx, data.reference, data.amount, data.phone, network=data.network,
                                        currency=data.currency, description=data.description, method=data.method,
                                        email=data.email, payer=data.payer, return_url=data.return_url))


@dataclass
class Methods:
    currency: str = ""


@query("gateway.payment.methods", permission=COLLECT, audiences=GATEWAY)
def methods(ctx: Context, data: Methods) -> dict[str, Any]:
    """How payers can pay now, such as ["mobile_money", "card"]."""
    return {"methods": transactions.methods(ctx, data.currency)}


@dataclass
class PayOut:
    reference: str
    amount: str
    phone: str
    name: str = ""  # the receiver's name, as their account knows it
    network: str = ""
    currency: str = ""
    description: str = ""


@command("gateway.payment.pay_out", permission=PAY_OUT, audiences=GATEWAY)
def pay_out(ctx: Context, data: PayOut) -> dict[str, Any]:
    """Send money to someone."""
    return _answer(transactions.pay_out(ctx, data.reference, data.amount, data.phone, name=data.name,
                                        network=data.network, currency=data.currency, description=data.description))


@dataclass
class Refund:
    reference: str  # a new reference, for the refund itself
    payment: str  # the reference of your collection to give back
    amount: str = ""  # empty: all that is left
    description: str = ""


@command("gateway.payment.refund", permission=REFUND, audiences=GATEWAY)
def refund(ctx: Context, data: Refund) -> dict[str, Any]:
    """Give back part or all of what one of your collections took."""
    return _answer(transactions.refund(ctx, data.reference, data.payment, data.amount or None, data.description))


@dataclass
class Reference:
    reference: str


@query("gateway.payment.show", permission=READ, audiences=GATEWAY)
def show(ctx: Context, data: Reference) -> dict[str, Any]:
    """One of your transactions, by your reference."""
    return _answer(transactions.view(ctx, transactions.mine(ctx, data.reference)))


@command("gateway.payment.check", permission=READ, audiences=GATEWAY)
def check(ctx: Context, data: Reference) -> dict[str, Any]:
    """Ask the provider again how one of your transactions stands, when a callback is late."""
    return _answer(transactions.check(ctx, data.reference))


@query("gateway.payment.list", permission=READ, audiences=GATEWAY)
def listing(ctx: Context, data: Page) -> dict[str, Any]:
    """Your transactions, newest first."""
    return page_of(ctx, lambda before, limit: transactions.page(ctx, before, limit, ctx.actor.id), data,
                   lambda t: _answer(transactions.view(ctx, t)))


OPERATIONS = [collect, methods, pay_out, refund, show, check, listing]
