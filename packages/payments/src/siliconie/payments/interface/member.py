"""A person's own payments (the ``member`` audience): the ones they made or received here."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, Invalid, NotFound, Page, command, page_of, query

from ..application import payments
from ..application import saved
from . import shapes

MEMBER = ["member"]
OWN = "payments.own"
PERMISSIONS = [OWN]


def me(ctx: Context) -> UUID:
    if not ctx.actor.is_a("person"):
        raise Forbidden(code="person_required")
    return ctx.actor.id


@query("payments.payment.list", permission=OWN, audiences=MEMBER)
def listing(ctx: Context, data: Page) -> dict[str, Any]:
    """The payments you made or received here, newest first."""
    person = me(ctx)
    return page_of(ctx, lambda before, limit: payments.page(ctx, before, limit, person=person), data,
                   shapes.payment)


@dataclass
class One:
    id: UUID


@query("payments.payment.show", permission=OWN, audiences=MEMBER)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A payment you made or received here."""
    person, p = me(ctx), payments.get(ctx, data.id)
    if person not in (p.person, p.created_by):
        raise NotFound(code="payment_not_found")
    return shapes.payment(p)


@query("payments.saved.list", permission=OWN, audiences=MEMBER)
def saved_list(ctx: Context) -> dict[str, Any]:
    """The ways of paying you chose to keep, the one you prefer first. Cards are kept by the provider: only a
    label is here."""
    return {"items": saved.listing(me(ctx))}


@dataclass
class Keep:
    kind: str  # mobile_money or card
    account: str  # the number; for a card, your email or phone
    agree: bool = False  # you agree to the platform keeping it for you
    network: str = ""
    label: str = ""


@command("payments.saved.add", permission=OWN, audiences=MEMBER)
def saved_add(ctx: Context, data: Keep) -> dict[str, Any]:
    """Keep a way of paying for next time. Only with ``agree``: nothing is kept without your say."""
    if not data.agree:
        raise Invalid(fields={"agree": "agree_required"})
    return saved.remember(me(ctx), data.kind, data.account, network=data.network, label=data.label)


@command("payments.saved.prefer", permission=OWN, audiences=MEMBER)
def saved_prefer(ctx: Context, data: One) -> dict[str, Any]:
    """Make one of your saved ways the one offered first."""
    return saved.prefer(me(ctx), data.id)


@command("payments.saved.remove", permission=OWN, audiences=MEMBER)
def saved_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Forget one of your saved ways of paying (and, for a card, the provider's handle to it)."""
    saved.remove(me(ctx), data.id)
    return {"removed": True}


OPERATIONS = [listing, show, saved_list, saved_add, saved_prefer, saved_remove]
