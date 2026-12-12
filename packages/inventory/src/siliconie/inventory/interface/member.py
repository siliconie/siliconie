"""Digital goods for the people who bought them, at the platform's root (``member``): what they were handed, from
any place, and opening it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import digital
from ..application.ports import store
from . import shapes

MEMBER = ["member"]
MINE = "inventory.mine"
PERMISSIONS = [MINE]
OPEN_LIMIT = (Limit(30, 60, per="actor"),)


@query("inventory.grant.mine", permission=MINE, audiences=MEMBER)
def grant_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """Digital goods you were handed, newest first."""
    s = store()
    cache: dict[str, Any] = {}

    def fetch(before: str | None, limit: int) -> list[Any]:
        found = digital.mine(ctx, before, limit)
        cache.update({"items": s.items.many([g.item_id for g in found])})
        return found

    def shape(g: Any) -> dict[str, Any]:
        return shapes.grant(g, cache["items"].get(g.item_id), s.deliverables.get(g.deliverable_id))

    return page_of(ctx, fetch, data, shape)


@dataclass
class ById:
    id: UUID


@command("inventory.grant.open", permission=MINE, audiences=MEMBER, limits=OPEN_LIMIT)
def grant_open(ctx: Context, data: ById) -> dict[str, Any]:
    """What one of your digital goods gives now: a short-lived download link (counting a download), the access
    link, or the licence key."""
    return digital.open_grant(ctx, data.id)


OPERATIONS = [grant_mine, grant_open]
