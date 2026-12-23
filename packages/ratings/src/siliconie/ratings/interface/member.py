"""Rating things, and reading others' ratings (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import rating
from ..application.ports import refusals, store
from ..domain import rules
from . import shapes
from .common import About, Listing, One

MEMBER = ["member"]
RATE, READ = "ratings.rate", "ratings.see"
PERMISSIONS = [RATE, READ]


@query("ratings.subject.show", permission=READ, audiences=MEMBER)
def subject_show(ctx: Context, data: About) -> dict[str, Any]:
    """A thing's totals and your own rating of it."""
    with refusals():
        found = rating.about(ctx, data.type, data.subject)
    s = store().ratings
    mine = s.of_person(data.type, data.subject, ctx.actor.id)
    return {"title": found.title, **rules.stats(s.of_subject(data.type, data.subject)),
            "mine": shapes.rating(mine) if mine else None}


@query("ratings.subject.list", permission=READ, audiences=MEMBER)
def subject_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """A thing's ratings that are shown, newest first."""
    with refusals():
        rating.about(ctx, data.type, data.subject)
    return page_of(ctx, lambda after, limit: store().ratings.page(
        ctx.container.id, data.type, data.subject, after, limit, shown_only=True), data, shapes.rating)


@dataclass
class Rate:
    type: str
    subject: str
    score: int  # 1 to 5
    criteria: dict[str, int] | None = None  # {"quality": 5, "delivery": 4}
    text: str = ""


@command("ratings.rate", permission=RATE, audiences=MEMBER)
def rate(ctx: Context, data: Rate) -> dict[str, Any]:
    """Rate a thing; rating it again changes your rating."""
    with refusals():
        return shapes.rating(rating.rate(ctx, vars(data)))


@command("ratings.withdraw", permission=RATE, audiences=MEMBER)
def withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        rating.withdraw(ctx, data.id)
    return {"withdrawn": True}


@query("ratings.mine.list", permission=RATE, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().ratings.page(
        ctx.container.id, "", "", after, limit, person=ctx.actor.id), data, shapes.rating)


OPERATIONS = [subject_show, subject_list, rate, withdraw, mine_list]
