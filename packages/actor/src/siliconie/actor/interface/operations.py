"""Actor's operations, for every kind at once: show one actor, search actors by handle or name, and, for the
platform's staff, list every actor and archive or restore one. A kind adds operations of its own in its
package."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query, types

from ..application import actors
from ..application.kinds import kinds
from ..application.ports import refusals, store
from ..domain import rules
from ..domain.errors import Rejected
from . import shapes

READ = "actor.read"
LIST = "actor.list"
MANAGE = "actor.manage"
PERMISSIONS = [READ, LIST, MANAGE]
EVERYONE = ["member", "manage", "platform"]
STAFF = ["platform"]


@dataclass
class ById:
    id: UUID


@query("actor.show", permission=READ, audiences=EVERYONE)
def show(ctx: Context, data: ById) -> dict[str, Any]:
    """An actor of any kind: its name, handle, picture, whether it is active, and its kind's own details."""
    return shapes.by_id(data.id)


@dataclass
class Search:
    text: str
    kinds: list[str] | None = None  # empty: every kind
    limit: int = 20


@query("actor.search", permission=READ, audiences=EVERYONE)
def search(ctx: Context, data: Search) -> dict[str, Any]:
    """Active actors whose handle starts with the text or whose name contains it, handles first."""
    if data.kinds and not set(data.kinds) <= set(kinds()):
        with refusals():
            raise Rejected("kinds", "invalid")
    if not 1 <= data.limit <= rules.MAX_SEARCH:
        with refusals():
            raise Rejected("limit", "out_of_range")
    return {"items": shapes.many(actors.search(data.text, data.limit, data.kinds))}


@dataclass
class Listing(Page):
    kind: str = ""  # a kind of actor, with every kind below it; empty for all
    status: str = ""  # active, locked, closed or archived; empty for all


@query("actor.list", permission=LIST, audiences=STAFF)
def list_actors(ctx: Context, data: Listing) -> dict[str, Any]:
    """Every actor on the platform, newest first."""
    with refusals():
        if data.status:
            rules.check_status(data.status)
        if data.kind and not types.is_a(data.kind, "actor"):
            raise Rejected("kind", "invalid")
    wanted = types.kinds(data.kind) if data.kind else None
    return page_of(ctx, lambda before, limit: store().actors.page(before, limit, kinds=wanted, status=data.status),
                   data, lambda a: shapes.many([a], staff=True)[0])


@command("actor.archive", permission=MANAGE, resource="actor.actor", audiences=STAFF)
def archive(ctx: Context, data: ById) -> dict[str, Any]:
    """Archive an actor: it stays, and is shown as inactive."""
    actors.archive(ctx, data.id, True)
    return shapes.by_id(data.id, staff=True)


@command("actor.restore", permission=MANAGE, resource="actor.actor", audiences=STAFF)
def restore(ctx: Context, data: ById) -> dict[str, Any]:
    """Restore an archived actor."""
    actors.archive(ctx, data.id, False)
    return shapes.by_id(data.id, staff=True)


OPERATIONS = [show, search, list_actors, archive, restore]
