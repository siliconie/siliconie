"""A place's payment links: made, changed, paused and listed by its administrators."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from siliconie.form.interface import api as forms
from siliconie.kernel import Context, NotFound, new_id

from ..domain import rules
from ..domain.entities import FIXED, OPEN, Link
from ..domain.errors import Rejected
from .ports import now, refusals, store

UNSET: Any = object()  # a field left out of a change


def get(ctx: Context, link_id: UUID) -> Link:
    found = store().links.get(link_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="payment_link_not_found")
    return found


def _payer_form(form_id: UUID | None, sign_in: bool) -> UUID | None:
    """A form, in the link's place, that payers answer before paying. It must take answers, not ask for a
    payment itself, and be open to the link's payers: a form for signed-in people needs a link that signs in."""
    if form_id is None:
        return None
    found = forms.for_payers(form_id)
    if found is None:
        raise Rejected("form", "payer_form_missing")
    if found["status"] != "published":
        raise Rejected("form", "payer_form_not_taking")
    if found["pay"]:
        raise Rejected("form", "payer_form_asks_payment")
    if found["audience"] != "public" and not sign_in:
        raise Rejected("form", "payer_form_needs_sign_in")
    return form_id


def create(ctx: Context, title: str, *, amount_type: str = FIXED, amount: Any = None, min_amount: Any = None,
           max_amount: Any = None, currency: str = "", description: str = "", max_uses: int | None = None,
           expires_at: datetime | None = None, sign_in: bool = False, form_id: UUID | None = None) -> Link:
    with refusals():
        form_id = _payer_form(form_id, bool(sign_in))
        fixed, low, high = rules.amounts(amount_type, amount, min_amount, max_amount)
        link = Link(id=new_id(), container_id=ctx.container.id, slug=rules.slug(), title=rules.title(title),
                    currency=rules.currency(currency or str(ctx.settings("payments.currency") or "TZS")),
                    amount_type=amount_type, amount=fixed, min_amount=low, max_amount=high,
                    description=rules.description(description), max_uses=rules.uses(max_uses),
                    expires_at=expires_at, sign_in=bool(sign_in), form_id=form_id, created_by=ctx.actor.id,
                    created_at=now(), updated_at=now())
    while store().links.by_slug(link.slug) is not None:  # one in a trillion, but never two links on one address
        link.slug = rules.slug()
    store().links.add(link)
    return link


def bring_in(ctx: Context, title: str, *, amount: Any, currency: str, description: str = "", active: bool = True,
             expires_at: datetime | None = None, created_at: datetime | None = None) -> Link:
    """A link as another system kept it, such as one being moved from: fixed when it has an amount, open when not,
    dated as it was there. Its address is new; the caller keeps the old one if it must answer it."""
    with refusals():
        try:
            given = Decimal(str(amount)) if amount not in (None, "") else Decimal("0")
        except InvalidOperation:
            given = Decimal("0")
        fixed = rules.money(given, "amount") if given > 0 else None  # no amount, or 0: the payer chooses
        kind = FIXED if fixed else OPEN
        at = created_at or now()
        link = Link(id=new_id(), container_id=ctx.container.id, slug=rules.slug(), title=rules.title(title or "Payment"),
                    currency=rules.currency(currency or "TZS"), amount_type=kind, amount=fixed,
                    description=rules.description(description or ""), active=bool(active), expires_at=expires_at,
                    created_by=None, created_at=at, updated_at=at)
    while store().links.by_slug(link.slug) is not None:
        link.slug = rules.slug()
    store().links.add(link)
    return link


def change(ctx: Context, link_id: UUID, **changes: Any) -> Link:
    """Change what a link says or asks for. Its address and what was paid through it stay."""
    link = get(ctx, link_id)
    given = {k: v for k, v in changes.items() if v is not UNSET}
    with refusals():
        if "title" in given:
            link.title = rules.title(given["title"])
        if "description" in given:
            link.description = rules.description(given["description"])
        if {"amount_type", "amount", "min_amount", "max_amount"} & given.keys():
            kind = given.get("amount_type", link.amount_type)
            link.amount, link.min_amount, link.max_amount = rules.amounts(
                kind, given.get("amount", link.amount if kind == FIXED else None),
                given.get("min_amount", link.min_amount), given.get("max_amount", link.max_amount))
            link.amount_type = kind
        if "max_uses" in given:
            link.max_uses = rules.uses(given["max_uses"])
        if "expires_at" in given:
            link.expires_at = given["expires_at"]
        if "active" in given:
            link.active = bool(given["active"])
        if {"sign_in", "form_id"} & given.keys():
            link.sign_in = bool(given.get("sign_in", link.sign_in))
            link.form_id = _payer_form(given.get("form_id", link.form_id), link.sign_in)
    link.updated_at = now()
    store().links.save(link)
    return link


def page(ctx: Context, before: str | None, limit: int) -> list[Link]:
    return store().links.page(ctx.container.id, before, limit)


def payments_page(ctx: Context, before: str | None, limit: int, link_id: UUID | None):
    if link_id is not None:
        get(ctx, link_id)
    return store().payments.page(ctx.container.id, before, limit, link_id=link_id)
