"""An invoice from its link, for anyone holding it, signed in or not: see it, pay it by mobile money or card, or (signed
in) ask others to pay it with Pay For Me."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Unauthenticated, command, query
from siliconie.kernel.isolation import system_context

from ..application import invoices, paying
from ..application.ports import store
from . import shapes

LOOK = "billing.public"  # only these operations use it, so anyone may
LOOK_LIMIT = (Limit(60, 60, per="address"),)
PAY_LIMIT = (Limit(10, 60, per="address"), Limit(60, 3600, per="address"))


@dataclass
class ByToken:
    token: str


def _person(ctx: Context) -> Any:
    return ctx.actor.id if ctx.actor.is_a("person") else None


@query("billing.public.show", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def show(ctx: Context, data: ByToken) -> dict[str, Any]:
    """The invoice the link is for. ``yours``: it is among your invoices; ``claimable``: it is made out to your
    proved email address, and ``billing.public.claim`` keeps it among them. ``methods``: how it can be paid online
    now, such as ``mobile_money`` and ``card``; empty when it cannot."""
    inv = invoices.by_token(data.token)
    s = store()
    person = _person(ctx)
    with system_context(inv.container_id) as there:
        ways = paying.methods(there, inv.currency)
        need = paying.card_fields(there, inv.currency) if "card" in ways else []
    return {**shapes.invoice(inv, s.instalments.of(inv.id), s.payments.of(inv.id)),
            "yours": person is not None and inv.customer_id == person,
            "claimable": invoices.claimable(inv, person), "methods": ways,
            # for a card, what the payer must give beyond an email and a name, such as ["phone", "address", "city"]
            "card_fields": need}


@command("billing.public.claim", permission=LOOK, anonymous=True, limits=PAY_LIMIT)
def claim(ctx: Context, data: ByToken) -> dict[str, Any]:
    """Keep the invoice among your invoices; it must be made out to an email address you proved."""
    person = _person(ctx)
    if person is None:
        raise Unauthenticated(code="sign_in_to_claim")
    inv = invoices.claim(data.token, person)
    return {"id": inv.id, "yours": True}


@dataclass
class Pay:
    token: str
    phone: str = ""  # the mobile number that pays, or for a card the payer's email or phone; empty for a wallet
    amount: str | None = None  # empty: the whole balance
    instalment: UUID | None = None
    network: str = ""
    method: str = ""  # "card", or empty for mobile money
    name: str = ""
    payer: dict[str, str] = field(default_factory=dict)  # for a card: name, email, phone
    return_url: str = ""  # for a card: where the provider's page sends the payer back


@command("billing.public.pay", permission=LOOK, anonymous=True, limits=PAY_LIMIT)
def pay(ctx: Context, data: Pay) -> dict[str, Any]:
    """Pay the invoice, or part of it. A mobile payer confirms on their phone; a card payer goes to ``next_url``.
    Follow it with ``billing.public.payment``."""
    person = ctx.actor.id if ctx.actor.is_a("person") else None
    p, next_url = paying.pay_online(data.token, data.phone, amount=data.amount, instalment=data.instalment,
                                    network=data.network, method=data.method, name=data.name, payer=data.payer,
                                    return_url=data.return_url, person=person)
    return {**shapes.payment(p), "next_url": next_url or None}


@dataclass
class Ask:
    token: str
    amount: str | None = None  # empty: the whole balance
    instalment: UUID | None = None
    message: str = ""  # for the people asked


@command("billing.public.ask", permission=LOOK, anonymous=True, limits=PAY_LIMIT)
def ask(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask others to pay the invoice, or part of it, with Pay For Me; you must be signed in. Share the request's
    ``url``; the invoice shows the payment waiting until the request is paid, or closes without its goal."""
    if _person(ctx) is None:
        raise Unauthenticated(code="sign_in_to_ask")
    p, req = paying.ask_others(data.token, ctx.actor.id, amount=data.amount, instalment=data.instalment,
                               message=data.message)
    return {**shapes.payment(p), "request": req}


@dataclass
class Status:
    token: str
    payment: UUID


@query("billing.public.payment", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def payment(ctx: Context, data: Status) -> dict[str, Any]:
    """How a payment made through the link went."""
    return shapes.payment(paying.online_status(data.token, data.payment))


OPERATIONS = [show, claim, pay, ask, payment]
