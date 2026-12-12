"""A link's public page, for payers who are not signed in: see the link, pay, and see how the payment went.
Each is limited per address."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import paying
from . import shapes

PAY = "paylink.pay"  # only these operations use it, so anyone may
LOOK_LIMIT = (Limit(60, 60, per="address"),)
PAY_LIMIT = (Limit(10, 60, per="address"), Limit(30, 3600, per="address"))


@dataclass
class Slug:
    slug: str


@query("paylink.public.show", permission=PAY, anonymous=True, limits=LOOK_LIMIT)
def public_show(ctx: Context, data: Slug) -> dict[str, Any]:
    """What a link asks for, and whether it can be paid now."""
    return shapes.public(paying.find(data.slug), ctx.now)


@dataclass
class Pay:
    slug: str
    phone: str  # the mobile number that pays: the payer confirms on it
    network: str = ""  # such as Airtel; empty when the number tells
    amount: str | None = None  # for an open link
    name: str = ""
    method: str = ""  # "card" to pay by card on the provider's page; empty: mobile money
    payer: dict = field(default_factory=dict)  # for a card: name, email, phone, address, city, region, country
    return_url: str = ""  # where the card page sends the payer back to
    details: UUID | None = None  # when the link has a form: the payer's answer to it, from form.fill.submit


@command("paylink.public.pay", permission=PAY, anonymous=True, limits=PAY_LIMIT)
def public_pay(ctx: Context, data: Pay) -> dict[str, Any]:
    """Pay through a link: the payer is asked to confirm on their phone, or for a card (``phone`` is then their
    email or phone) is sent to the answer's ``next_url`` to pay there. Keep the answer's id to see how it went.
    A link that signs in needs the payer signed in; a link with a form needs their answer to it first."""
    person = ctx.actor.id if ctx.actor.kind == "person" else None
    return shapes.for_payer(*paying.pay(data.slug, data.phone, amount=data.amount, network=data.network,
                                        name=data.name, method=data.method, payer=data.payer,
                                        return_url=data.return_url, person=person, response=data.details))


@dataclass
class Status:
    slug: str
    payment: UUID


@query("paylink.public.status", permission=PAY, anonymous=True, limits=LOOK_LIMIT)
def public_status(ctx: Context, data: Status) -> dict[str, Any]:
    """How a payment made through the link went."""
    return shapes.for_payer(paying.status(data.slug, data.payment))


OPERATIONS = [public_show, public_pay, public_status]
