"""Engagement for people, at the platform's root (``member``): react, rate, bookmark, follow, share and report any
target they may see, read the state of a page of targets, their own activity, and the stickers they may use.
Targets are found by type and id, whatever place they are in."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import engaging, moderation, reading, stickers
from . import shapes

MEMBER = ["member"]
USE = "engagement.use"
PERMISSIONS = [USE]
PAGE_MAX = 100
QUICK = (Limit(60, 60, per="actor"), Limit(1000, 3600, per="actor"))
REPORTING = (Limit(10, 3600, per="actor"), Limit(30, 86400, per="actor"))


def _limit(n: int) -> int:
    return max(1, min(int(n or 20), PAGE_MAX))


@dataclass
class Target:
    target_type: str
    target_id: str


@dataclass
class React(Target):
    value: str = ""
    kind: str = "emoji"  # emoji | sticker (value is then the sticker's id)


@command("engagement.react", permission=USE, audiences=MEMBER, limits=QUICK)
def react(ctx: Context, data: React) -> dict[str, Any]:
    """Press a reaction on a target: adds it, takes it away when you had pressed it, or switches to it when the
    target allows one each. Answers ``action`` (added, removed or changed), the target's ``counts`` and ``mine``."""
    return engaging.react(ctx, data.target_type, data.target_id, data.kind, data.value)


@dataclass
class Rate(Target):
    value: int = 0
    review: str = ""
    criteria: dict[str, int] | None = None  # the target's named parts, such as {"taste": 5}


@command("engagement.rate", permission=USE, audiences=MEMBER, limits=QUICK)
def rate(ctx: Context, data: Rate) -> dict[str, Any]:
    """Rate a target, with an optional review, or change your rating. Only targets whose owner allows ratings."""
    return shapes.rating(engaging.rate(ctx, data.target_type, data.target_id, data.value, data.review,
                                       data.criteria))


@dataclass
class Answer:
    id: UUID  # the rating
    reply: str  # empty to take a reply away


@command("engagement.rating.reply", permission=USE, audiences=MEMBER, limits=QUICK)
def rating_reply(ctx: Context, data: Answer) -> dict[str, Any]:
    """Answer a rating, as one of the target's moderators (such as the shop); the person who rated is told."""
    return shapes.rating(moderation.reply(ctx, data.id, data.reply))


@dataclass
class Hide:
    id: UUID  # the rating
    hidden: bool = True
    reason: str = ""  # needed to hide


@command("engagement.rating.hide", permission=USE, audiences=MEMBER, limits=QUICK)
def rating_hide(ctx: Context, data: Hide) -> dict[str, Any]:
    """Hide an unfair rating with a reason, or show it again, as one of the target's moderators. Hidden ratings
    are not shown to others or counted."""
    return shapes.rating(moderation.hide(ctx, data.id, data.hidden, data.reason))


@command("engagement.unrate", permission=USE, audiences=MEMBER, limits=QUICK)
def unrate(ctx: Context, data: Target) -> dict[str, Any]:
    engaging.unrate(ctx, data.target_type, data.target_id)
    return {"removed": True}


@dataclass
class Keep(Target):
    collection: str = ""


@command("engagement.bookmark", permission=USE, audiences=MEMBER, limits=QUICK)
def bookmark(ctx: Context, data: Keep) -> dict[str, Any]:
    """Keep a target, unfiled or in a named collection; bookmarking it again moves it."""
    return shapes.bookmark(engaging.bookmark(ctx, data.target_type, data.target_id, data.collection))


@command("engagement.unbookmark", permission=USE, audiences=MEMBER, limits=QUICK)
def unbookmark(ctx: Context, data: Target) -> dict[str, Any]:
    engaging.unbookmark(ctx, data.target_type, data.target_id)
    return {"removed": True}


@command("engagement.follow", permission=USE, audiences=MEMBER, limits=QUICK)
def follow(ctx: Context, data: Target) -> dict[str, Any]:
    """Follow a target, to be told what its package tells followers (such as new messages in a thread)."""
    return shapes.follow(engaging.follow(ctx, data.target_type, data.target_id))


@command("engagement.unfollow", permission=USE, audiences=MEMBER, limits=QUICK)
def unfollow(ctx: Context, data: Target) -> dict[str, Any]:
    engaging.unfollow(ctx, data.target_type, data.target_id)
    return {"removed": True}


@dataclass
class ShareTo(Target):
    destination_type: str = ""  # such as thread.thread; empty when shared outside the platform
    destination_id: str = ""
    note: str = ""


@command("engagement.share", permission=USE, audiences=MEMBER, limits=QUICK)
def share(ctx: Context, data: ShareTo) -> dict[str, Any]:
    """Share a target to another you may see, such as a thread, or record that you shared it outside."""
    return shapes.share(engaging.share(ctx, data.target_type, data.target_id, data.destination_type,
                                       data.destination_id, data.note))


@dataclass
class ReportIt(Target):
    reason: str = ""  # spam, abuse, harassment, violence, nudity, misinformation, copyright or other
    details: str = ""  # needed when the reason is other


@command("engagement.report", permission=USE, audiences=MEMBER, limits=REPORTING)
def report(ctx: Context, data: ReportIt) -> dict[str, Any]:
    """Report a target to its moderators. You may have one open report on a target."""
    return shapes.report(engaging.report(ctx, data.target_type, data.target_id, data.reason, data.details))


@dataclass
class State:
    target_type: str
    targets: list[str] = field(default_factory=list)  # at most 100
    parts: list[str] = field(default_factory=list)  # counts, mine, rating, can; empty: all


@query("engagement.state", permission=USE, audiences=MEMBER)
def state(ctx: Context, data: State) -> dict[str, Any]:
    """The state of a page of targets of one type, by id. Targets you may not see are left out."""
    return {"targets": reading.state(ctx, data.target_type, data.targets, data.parts)}


@query("engagement.summary", permission=USE, audiences=MEMBER)
def summary(ctx: Context, data: Target) -> dict[str, Any]:
    """One target: counts, ratings, what you did, what you may do; for its moderators, its open reports."""
    return reading.summary(ctx, data.target_type, data.target_id)


@dataclass
class Who(Target):
    key: str = ""  # one reaction, such as emoji:👍
    before: str | None = None
    limit: int = 20


@query("engagement.reactions", permission=USE, audiences=MEMBER)
def reactions(ctx: Context, data: Who) -> dict[str, Any]:
    """Who reacted to a target, newest first."""
    n = _limit(data.limit)
    return shapes.page(shapes.reactions(reading.reactions(ctx, data.target_type, data.target_id, data.key,
                                                          data.before, n)), n)


@dataclass
class Reviews(Target):
    all: bool = False  # every rating, not only those with a review
    before: str | None = None
    limit: int = 20


@query("engagement.reviews", permission=USE, audiences=MEMBER)
def reviews(ctx: Context, data: Reviews) -> dict[str, Any]:
    n = _limit(data.limit)
    rows = reading.reviews(ctx, data.target_type, data.target_id, data.before, n, reviews_only=not data.all)
    return shapes.page(shapes.ratings(rows), n)


@dataclass
class Mine:
    kind: str = "bookmarks"  # reactions, ratings, bookmarks, follows or mentions
    collection: str | None = None
    target_type: str = ""
    before: str | None = None
    limit: int = 20


@query("engagement.mine", permission=USE, audiences=MEMBER)
def mine(ctx: Context, data: Mine) -> dict[str, Any]:
    """What you did, newest first, or where others mentioned you. Only targets you may still see."""
    n = _limit(data.limit)
    rows = reading.activity(ctx, data.kind, data.before, n, data.collection, data.target_type)
    out = shapes.page(shapes.activity(data.kind, rows), n)
    return out


@dataclass
class Nothing:
    pass


@query("engagement.collections", permission=USE, audiences=MEMBER)
def collections(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Your bookmark collections and how many each holds; "" is unfiled."""
    return {"items": [{"name": name, "count": n} for name, n in reading.collections(ctx)]}


@dataclass
class Top:
    target_type: str
    metric: str = "reactions"  # reactions, ratings, bookmarks, follows or shares
    place: UUID | None = None
    limit: int = 20


@query("engagement.top", permission=USE, audiences=MEMBER)
def top(ctx: Context, data: Top) -> dict[str, Any]:
    """The most engaged targets of a type, of one place or all; for ratings, the best rated."""
    return {"items": reading.top(ctx, data.target_type, data.metric, data.place, _limit(data.limit))}


@dataclass
class MyReports:
    before: str | None = None
    limit: int = 20


@query("engagement.report.mine", permission=USE, audiences=MEMBER)
def my_reports(ctx: Context, data: MyReports) -> dict[str, Any]:
    """Your reports, with what the moderators decided."""
    n = _limit(data.limit)
    return shapes.page(shapes.reports(moderation.mine(ctx, data.before, n)), n)


@dataclass
class TargetReports(Target):
    status: str = ""
    before: str | None = None
    limit: int = 20


@query("engagement.report.of_target", permission=USE, audiences=MEMBER)
def target_reports(ctx: Context, data: TargetReports) -> dict[str, Any]:
    """A target's reports, for its moderators (such as its author or the place's managers)."""
    n = _limit(data.limit)
    rows = moderation.of_target(ctx, data.target_type, data.target_id, data.status, data.before, n)
    return shapes.page(shapes.reports(rows, moderator=True), n)


@dataclass
class ToDecide:
    place: UUID
    status: str = "open"  # open, under_review, resolved or dismissed; empty for every one
    before: str | None = None
    limit: int = 20


@query("engagement.report.to_decide", permission=USE, audiences=MEMBER)
def to_decide(ctx: Context, data: ToDecide) -> dict[str, Any]:
    """The reports in a place that you may decide, such as on messages in conversations you run, each with what it
    is about (``about``: title and link)."""
    n = _limit(data.limit)
    rows = moderation.to_decide(ctx, data.place, data.status, data.before, n)
    items = shapes.reports(rows, moderator=True)
    for item, row in zip(items, rows):
        item["about"] = moderation.about(ctx, row)
    return shapes.page(items, n)


@dataclass
class Decide:
    id: UUID
    status: str  # under_review, resolved or dismissed
    note: str = ""  # shown to the reporter


@command("engagement.report.decide", permission=USE, audiences=MEMBER)
def decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Move a report on, as one of the target's moderators or the platform's."""
    return shapes.report(moderation.decide(ctx, data.id, data.status, data.note), moderator=True)


@dataclass
class Where:
    place: UUID | None = None  # empty: only the platform's stickers


@query("engagement.stickers", permission=USE, audiences=MEMBER)
def available(ctx: Context, data: Where) -> dict[str, Any]:
    """The sticker packs you may use in a place: the platform's, the place's and those of the places it is in.
    Each sticker's ``url`` works for fifteen minutes."""
    return {"packs": shapes.packs(stickers.available(ctx, data.place))}


OPERATIONS = [react, rate, unrate, bookmark, unbookmark, follow, unfollow, share, report, state, summary, reactions,
              reviews, mine, collections, top, my_reports, target_reports, to_decide, decide, available, rating_reply,
              rating_hide]
