"""Promotions for a place's staff (``manage``): sales, codes, bundles and free delivery."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import promotions
from . import shapes

MANAGE = ["manage"]
MANAGE_PROMOTIONS = "promotions.manage"
PERMISSIONS = [MANAGE_PROMOTIONS]


@dataclass
class Listing(Page):
    status: str = ""  # live, scheduled, used_up or ended; empty for all


@query("promotions.promotion.list", permission=MANAGE_PROMOTIONS, audiences=MANAGE)
def promotion_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's promotions, newest first, or those in one state."""
    return page_of(ctx, lambda after, limit: promotions.listed(ctx, data.status, after, limit), data,
                   shapes.promotion)


@dataclass
class ById:
    id: UUID


@query("promotions.promotion.show", permission=MANAGE_PROMOTIONS, audiences=MANAGE)
def promotion_show(ctx: Context, data: ById) -> dict[str, Any]:
    return shapes.promotion(promotions.find(ctx, data.id))


@dataclass
class Fields:
    name: str | None = None  # what buyers see; empty: what it gives, such as "10% off"
    kind: str | None = None  # sale (applies by itself) or code (when the buyer gives it)
    code: str | None = None  # for a code: 3 to 24 letters, digits and dashes
    benefit: str | None = None  # percent, amount, bundle or free_delivery
    value: str | None = None  # the percentage or the amount off
    bundle_quantity: int | None = None  # for a bundle: this many units together...
    bundle_price: str | None = None  # ...cost this
    scope: str | None = None  # all, items or categories
    targets: list[str] | None = None  # item or category ids, by scope
    currency: str | None = None  # for amounts, bundle prices and a minimum
    min_subtotal: str | None = None  # what it covers must come to first
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    max_uses: int | None = None
    max_per_person: int | None = None


def _given(data: Any, keys: list[str] | None = None) -> dict[str, Any]:
    out = {k: getattr(data, k) for k in promotions.FIELDS if getattr(data, k) is not None}
    for k in keys or []:  # fields cleared on purpose
        out[k] = None
    return out


@command("promotions.promotion.create", permission=MANAGE_PROMOTIONS, audiences=MANAGE)
def promotion_create(ctx: Context, data: Fields) -> dict[str, Any]:
    """Start a promotion: a sale on everything, some items or categories; a code; a bundle price; or free
    delivery over an amount. It is on from ``starts_at`` (now, when empty) until ``ends_at``."""
    return shapes.promotion(promotions.create(ctx, _given(data)))


@dataclass(kw_only=True)
class Change(Fields):
    id: UUID
    clear: list[str] = field(default_factory=list)  # fields to empty: starts_at, ends_at, max_uses...


@command("promotions.promotion.update", permission=MANAGE_PROMOTIONS, audiences=MANAGE)
def promotion_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a promotion that has not ended. Orders that used it keep what it took off."""
    clear = [k for k in data.clear if k in ("starts_at", "ends_at", "max_uses", "max_per_person")]
    return shapes.promotion(promotions.update(ctx, data.id, _given(data, clear)))


@command("promotions.promotion.end", permission=MANAGE_PROMOTIONS, audiences=MANAGE)
def promotion_end(ctx: Context, data: ById) -> dict[str, Any]:
    """Stop a promotion now."""
    return shapes.promotion(promotions.end(ctx, data.id))


@command("promotions.promotion.delete", permission=MANAGE_PROMOTIONS, audiences=MANAGE)
def promotion_delete(ctx: Context, data: ById) -> dict[str, Any]:
    """Delete a promotion nothing has used; end one that was used instead."""
    promotions.delete(ctx, data.id)
    return {"deleted": True}


OPERATIONS = [promotion_list, promotion_show, promotion_create, promotion_update, promotion_end, promotion_delete]
