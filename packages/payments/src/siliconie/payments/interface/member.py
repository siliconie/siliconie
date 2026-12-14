"""A person's own payments (the ``member`` audience): the ones they made or received here."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, NotFound, Page, page_of, query

from ..application import payments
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


OPERATIONS = [listing, show]
