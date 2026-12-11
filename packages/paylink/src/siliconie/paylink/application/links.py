"""A place's payment links: made, changed, paused and listed by its administrators."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, new_id

from ..domain import rules
from ..domain.entities import FIXED, Link
from .ports import now, refusals, store

UNSET: Any = object()  # a field left out of a change


def get(ctx: Context, link_id: UUID) -> Link:
    found = store().links.get(link_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="payment_link_not_found")
    return found


def create(ctx: Context, title: str, *, amount_type: str = FIXED, amount: Any = None, min_amount: Any = None,
           max_amount: Any = None, currency: str = "", description: str = "", max_uses: int | None = None,
           expires_at: datetime | None = None) -> Link:
    with refusals():
        fixed, low, high = rules.amounts(amount_type, amount, min_amount, max_amount)
        link = Link(id=new_id(), container_id=ctx.container.id, slug=rules.slug(), title=rules.title(title),
                    currency=rules.currency(currency or str(ctx.settings("payments.currency") or "TZS")),
                    amount_type=amount_type, amount=fixed, min_amount=low, max_amount=high,
                    description=rules.description(description), max_uses=rules.uses(max_uses),
                    expires_at=expires_at, created_by=ctx.actor.id, created_at=now(), updated_at=now())
    while store().links.by_slug(link.slug) is not None:  # one in a trillion, but never two links on one address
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
    link.updated_at = now()
    store().links.save(link)
    return link


def page(ctx: Context, before: str | None, limit: int) -> list[Link]:
    return store().links.page(ctx.container.id, before, limit)


def payments_page(ctx: Context, before: str | None, limit: int, link_id: UUID | None):
    if link_id is not None:
        get(ctx, link_id)
    return store().payments.page(ctx.container.id, before, limit, link_id=link_id)
