"""A place's ratings, for the people who run it (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, page_of, query

from ..application import rating
from ..application.ports import refusals, store
from ..domain import rules
from . import shapes
from .common import About, Listing

MANAGE = ["manage"]
READ, WRITE = "ratings.read", "ratings.manage"
PERMISSIONS = [READ, WRITE]


@query("ratings.list", permission=READ, audiences=MANAGE)
def rating_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """Every rating here, hidden ones too."""
    return page_of(ctx, lambda after, limit: store().ratings.page(
        ctx.container.id, data.type, data.subject, after, limit), data, lambda r: shapes.rating(r, staff=True))


@query("ratings.stats", permission=READ, audiences=MANAGE)
def stats(ctx: Context, data: About) -> dict[str, Any]:
    with refusals():
        found = rating.about(ctx, data.type, data.subject)
    return {"title": found.title, **rules.stats(store().ratings.of_subject(data.type, data.subject))}


@dataclass
class Reply:
    id: UUID
    reply: str  # empty to take a reply away


@command("ratings.reply", permission=WRITE, audiences=MANAGE)
def reply(ctx: Context, data: Reply) -> dict[str, Any]:
    with refusals():
        return shapes.rating(rating.reply(ctx, data.id, data.reply), staff=True)


@dataclass
class Hide:
    id: UUID
    hidden: bool = True
    reason: str = ""


@command("ratings.hide", permission=WRITE, audiences=MANAGE)
def hide(ctx: Context, data: Hide) -> dict[str, Any]:
    """Hide an unfair rating, with a reason, or show it again. Hidden ratings do not count."""
    with refusals():
        return shapes.rating(rating.hide(ctx, data.id, data.hidden, data.reason), staff=True)


OPERATIONS = [rating_list, stats, reply, hide]
