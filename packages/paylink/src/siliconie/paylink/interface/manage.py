"""Payment links for a place's administrators (``manage``): make, change, pause and list them, and see what was
paid through each. Share a link's ``url`` (the setting ``paylink.public_url`` and its slug)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import links
from ..application.links import UNSET
from . import shapes

MANAGE = ["manage"]
READ = "paylink.read"
MANAGE_PERMISSION = "paylink.manage"
PERMISSIONS = [READ, MANAGE_PERMISSION]
BASE = "paylink.public_url"


def _shown(ctx: Context, item) -> dict[str, Any]:
    return shapes.link(item, ctx.now, str(ctx.settings(BASE) or ""))


@dataclass
class NewLink:
    title: str
    amount_type: str = "fixed"  # fixed, or open: the payer chooses
    amount: str | None = None  # for a fixed link
    min_amount: str | None = None  # for an open link
    max_amount: str | None = None
    currency: str = ""  # empty: the place's payments.currency
    description: str = ""
    max_uses: int | None = None  # empty: no limit; 1 for a one-time invoice
    expires_at: datetime | None = None
    sign_in: bool = False  # payers must be signed in
    form: UUID | None = None  # a published form, in this place, payers answer before paying


@command("paylink.link.create", permission=MANAGE_PERMISSION, audiences=MANAGE)
def link_create(ctx: Context, data: NewLink) -> dict[str, Any]:
    """Make a payment link."""
    return _shown(ctx, links.create(ctx, data.title, amount_type=data.amount_type, amount=data.amount,
                                    min_amount=data.min_amount, max_amount=data.max_amount, currency=data.currency,
                                    description=data.description, max_uses=data.max_uses,
                                    expires_at=data.expires_at, sign_in=data.sign_in, form_id=data.form))


@dataclass
class Change:
    id: UUID
    title: str | None = None
    description: str | None = None
    amount_type: str | None = None
    amount: str | None = None
    min_amount: str | None = None
    max_amount: str | None = None
    max_uses: int | None = None
    expires_at: datetime | None = None
    active: bool | None = None
    sign_in: bool | None = None
    form: UUID | None = None
    clear: list[str] | None = None  # of max_uses, expires_at, min_amount, max_amount, form: set them back to none


@command("paylink.link.update", permission=MANAGE_PERMISSION, audiences=MANAGE)
def link_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a link, or pause it (``active`` false). Its address and what was paid through it stay."""
    given = {k: getattr(data, k) for k in ("title", "description", "amount_type", "amount", "min_amount",
                                           "max_amount", "max_uses", "expires_at", "active", "sign_in")}
    given["form_id"] = data.form
    changes = {k: (UNSET if v is None else v) for k, v in given.items()}
    for name in data.clear or []:
        if name in ("max_uses", "expires_at", "min_amount", "max_amount"):
            changes[name] = None
        if name == "form":
            changes["form_id"] = None
    return _shown(ctx, links.change(ctx, data.id, **changes))


@dataclass
class One:
    id: UUID


@query("paylink.link.show", permission=READ, audiences=MANAGE)
def link_show(ctx: Context, data: One) -> dict[str, Any]:
    """A link, with how many paid through it and how much."""
    return _shown(ctx, links.get(ctx, data.id))


@query("paylink.link.list", permission=READ, audiences=MANAGE)
def link_list(ctx: Context, data: Page) -> dict[str, Any]:
    """The place's links, newest first."""
    return page_of(ctx, lambda before, limit: links.page(ctx, before, limit), data, lambda i: _shown(ctx, i))


@dataclass
class Payments(Page):
    link: UUID | None = None


@query("paylink.payment.list", permission=READ, audiences=MANAGE)
def payment_list(ctx: Context, data: Payments) -> dict[str, Any]:
    """Payments made through the place's links, or through one, newest first."""
    return page_of(ctx, lambda before, limit: links.payments_page(ctx, before, limit, data.link), data,
                   shapes.payment)


OPERATIONS = [link_create, link_update, link_show, link_list, payment_list]
