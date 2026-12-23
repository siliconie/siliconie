"""Reading engagement: the state of a page of targets at once, one target's summary, who reacted, reviews, a
person's own activity, and the most engaged targets."""
from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound

from ..domain import entities as e
from ..domain import rules
from .ports import Seen, is_moderator, owner_of, refusals, store

PARTS = ("counts", "mine", "rating", "can")
METRICS = ("reactions", "ratings", "bookmarks", "follows", "shares")


def _counts(c: e.Counter | None) -> dict[str, Any]:
    if c is None:
        return {"reactions": {}, "reactions_total": 0, "bookmarks": 0, "follows": 0, "shares": 0}
    return {"reactions": dict(c.reactions), "reactions_total": c.reactions_total, "bookmarks": c.bookmarks,
            "follows": c.follows, "shares": c.shares}


def _rating(c: e.Counter | None, r: e.RatingRules) -> dict[str, Any]:
    spread = {str(v): (c.ratings.get(str(v), 0) if c else 0) for v in range(r.low, r.high + 1)}
    return {"count": c.ratings_count if c else 0, "average": rules.average(c) if c else None,
            "spread": spread, "low": r.low, "high": r.high}


def _can(ctx: Context, owner: Any, target_id: str, r: e.Rules) -> dict[str, Any]:
    return {"actions": sorted(r.actions), "emojis": sorted(r.reactions.emojis), "stickers": r.reactions.stickers,
            "max_reactions": r.reactions.max_per_person,
            "moderate": is_moderator(ctx) or bool(owner.can_moderate(ctx, target_id))}


def state(ctx: Context, target_type: Any, target_ids: list[Any], parts: list[str]) -> dict[str, Any]:
    """The state of up to 100 targets of one type, for a page of them: their counts, what the person did with
    each, ratings and what the person may do. Targets the person may not see are left out."""
    with refusals():
        kind = rules.target_type(target_type)
        ids = list(dict.fromkeys(rules.target_id(t) for t in target_ids))
    if len(ids) > e.BATCH_MAX:
        raise Invalid(fields={"targets": "too_many"})
    wanted = set(parts or PARTS)
    if wanted - set(PARTS):
        raise Invalid(fields={"parts": "invalid"})
    owner = owner_of(kind)
    visible = owner.visible(ctx, ids)
    seen = [t for t in ids if t in visible]
    targets = [e.Target(kind, t) for t in seen]
    s = store()
    counters = s.counters.of(targets)
    person = ctx.actor.id
    mine: dict[str, dict[str, Any]] = defaultdict(lambda: {"reactions": [], "rating": None, "bookmark": None,
                                                           "follow": False})
    if "mine" in wanted:
        for r in s.reactions.of_people(targets, person):
            mine[r.target_id]["reactions"].append(rules.reaction_key(r.kind, r.value))
        for b in s.bookmarks.of_people(targets, person):
            mine[b.target_id]["bookmark"] = b.collection
        for f in s.follows.of_people(targets, person):
            mine[f.target_id]["follow"] = True
        for rt in s.ratings.of_people(targets, person):
            mine[rt.target_id]["rating"] = rt.value
    out: dict[str, Any] = {}
    for t in targets:
        c = counters.get(t)
        item: dict[str, Any] = {}
        r = rules.check_rules(owner.rules(ctx, t.id)) if wanted & {"rating", "can"} else None
        if "counts" in wanted:
            item["counts"] = _counts(c)
        if "mine" in wanted:
            item["mine"] = mine[t.id]
        if "rating" in wanted and r is not None and r.allows(e.RATE):
            item["rating"] = _rating(c, r.ratings)
        if "can" in wanted and r is not None:
            item["can"] = _can(ctx, owner, t.id, r)
        out[t.id] = item
    return out


def summary(ctx: Context, target_type: Any, target_id: Any) -> dict[str, Any]:
    """One target: its counts, ratings, the person's own engagement, what they may do and, for its moderators,
    how many reports are open."""
    seen = Seen(ctx, target_type, target_id)
    one = state(ctx, seen.target.type, [seen.target.id], list(PARTS))[seen.target.id]
    if one["can"]["moderate"]:
        c = store().counters.of([seen.target]).get(seen.target)
        one["reports_open"] = c.reports_open if c else 0
    names = seen.rules.ratings.criteria
    if one.get("rating") is not None and names:
        one["rating"]["criteria"] = rules.averages(store().ratings.shown(seen.target), names)
    return one


def reactions(ctx: Context, target_type: Any, target_id: Any, key: str, before: str | None,
              limit: int) -> list[e.Reaction]:
    """Who reacted to a target, newest first; ``key`` (``emoji:👍``) narrows to one reaction."""
    seen = Seen(ctx, target_type, target_id)
    return store().reactions.page(seen.target, before, limit, key=key)


def reviews(ctx: Context, target_type: Any, target_id: Any, before: str | None, limit: int,
            reviews_only: bool = True) -> list[e.Rating]:
    seen = Seen(ctx, target_type, target_id)
    if not seen.rules.allows(e.RATE):
        raise NotFound(code="target_not_found")
    moderator = is_moderator(ctx) or seen.owner.can_moderate(ctx, seen.target.id)
    return store().ratings.page(seen.target, before, limit, reviews_only=reviews_only, hidden_too=moderator)


def _visible(ctx: Context, rows: list[Any]) -> list[Any]:
    """Only rows about targets the person may still see."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_type[r.target_type].append(r.target_id)
    keep: set[tuple[str, str]] = set()
    for kind, ids in by_type.items():
        try:
            owner = owner_of(kind)
        except NotFound:
            continue
        keep |= {(kind, t) for t in owner.visible(ctx, ids)}
    return [r for r in rows if (r.target_type, r.target_id) in keep]


def activity(ctx: Context, kind: str, before: str | None, limit: int, collection: str | None = None,
             target_type: str = "") -> list[Any]:
    """What the person did, newest first: ``reactions``, ``ratings``, ``bookmarks`` (in one collection when named),
    ``follows`` or ``mentions`` (where others named them)."""
    s, person = store(), ctx.actor.id
    if kind == "reactions":
        rows: list[Any] = s.reactions.by_person(person, before, limit)
    elif kind == "ratings":
        rows = s.ratings.by_person(person, before, limit)
    elif kind == "bookmarks":
        rows = s.bookmarks.by_person(person, before, limit, collection=collection, target_type=target_type)
    elif kind == "follows":
        rows = s.follows.by_person(person, before, limit)
    elif kind == "mentions":
        rows = s.mentions.of_person(person, before, limit)
    else:
        raise Invalid(fields={"kind": "invalid"})
    return _visible(ctx, rows)


def collections(ctx: Context) -> list[tuple[str, int]]:
    return store().bookmarks.collections(ctx.actor.id)


def top(ctx: Context, target_type: Any, metric: str, place: UUID | None, limit: int) -> list[dict[str, Any]]:
    """The targets of one type with the most reactions, ratings, bookmarks, follows or shares; for ratings, the best
    rated. Only targets the person may see."""
    with refusals():
        kind = rules.target_type(target_type)
    if metric not in METRICS:
        raise Invalid(fields={"metric": "invalid"})
    owner = owner_of(kind)
    rows = store().counters.top(kind, place, metric, min(limit * 3, 300))
    seen = owner.visible(ctx, [c.target_id for c in rows])
    out = []
    for c in rows:
        if c.target_id not in seen:
            continue
        out.append({"target_type": kind, "target_id": c.target_id, "counts": _counts(c),
                    "ratings": {"count": c.ratings_count, "average": rules.average(c)}})
        if len(out) >= limit:
            break
    return out
