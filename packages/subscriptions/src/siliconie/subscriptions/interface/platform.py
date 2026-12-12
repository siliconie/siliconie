"""Subscriptions across the platform, for its staff (``platform``): every place's plans, subscribers and income,
and one subscription's history. Read only: a place's own managers act on its subscriptions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, page_of, query

from ..application import managing
from ..application.ports import store
from . import shapes

PLATFORM = ["platform"]
READ = "subscriptions.platform.read"
PERMISSIONS = [READ]


@dataclass
class Where:
    place: UUID | None = None  # empty: every place


@query("subscriptions.platform.overview", permission=READ, audiences=PLATFORM)
def overview(ctx: Context, data: Where) -> dict[str, Any]:
    """Each plan with subscribers by status and what it brings, of one place or all, with totals by currency."""
    return shapes.overview(managing.overview(data.place))


@dataclass
class Subscribers(Page):
    place: UUID | None = None
    plan: UUID | None = None
    status: str = ""
    person: UUID | None = None


@query("subscriptions.platform.subscribers", permission=READ, audiences=PLATFORM)
def subscribers(ctx: Context, data: Subscribers) -> dict[str, Any]:
    """Subscriptions, newest first, of one place or all."""
    return page_of(ctx, lambda before, limit: store().subscriptions.page(
        data.place, before, limit, plan_id=data.plan, status=data.status or None, person=data.person),
        data, lambda s: shapes.row(managing.rows([s])[0]))


@dataclass
class ById:
    id: UUID


@query("subscriptions.platform.subscription", permission=READ, audiences=PLATFORM)
def subscription(ctx: Context, data: ById) -> dict[str, Any]:
    """One subscription of any place, with its charges, usage and history."""
    from siliconie.kernel import NotFound

    sub = store().subscriptions.get(data.id)
    if sub is None:
        raise NotFound(code="subscription_not_found")
    return shapes.detail(managing.detail(sub))


OPERATIONS = [overview, subscribers, subscription]
