"""Finding things: one search over every listing in a space, with typo tolerance and filters, scored by match,
freshness, engagement, views, availability and featured slots (weights are the platform's settings); the same
product sold by several places put together; suggestions as people type; and feeds."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, Invalid

from siliconie.geo.interface import api as geo

from ..domain import entities as e
from ..domain import rules
from .ports import now, recommenders, space, store, weights

FEEDS = ("new", "popular", "near", "following", "for_you", "similar")
MAX_RESULTS = 1000


@dataclass
class Found:
    listing: e.Listing
    score: float
    distance_km: float | None = None
    sellers: list[e.Listing] = field(default_factory=list)
    promoted: bool = False


def _can_look(ctx: Context, q: e.Query) -> None:
    where = space(q.space)
    if where.scoped and not q.scope:
        raise Invalid(fields={"scope": "required"})
    if not where.scoped:
        q.scope = ""
    if not where.can_see(ctx, q.scope):
        raise Forbidden(code="cannot_look_here")


def _ranked(ctx: Context, q: e.Query, *, order: str = "score") -> list[Found]:
    s = store()
    found = s.listings.search(q)
    if not found and q.text:
        found = s.listings.similar(q)  # nothing matched word for word: allow for typos
    top = max((m for _, m in found), default=0.0) or 1.0
    at = now()
    promoted = {p.listing_id for p in s.promotions.live(q.space, q.scope, at)}
    w = weights(ctx)
    out: list[Found] = []
    for listing, match in found:
        distance = None
        if q.near is not None:
            if listing.latitude is None or listing.longitude is None:
                continue
            distance = round(geo.distance_km(q.near, (listing.latitude, listing.longitude)), 2)
            if q.within_km and distance > q.within_km:
                continue
        score = rules.score(w, listing, match=(match / top) if q.text else 0.0, at=at,
                            promoted=listing.id in promoted)
        out.append(Found(listing, score, distance, promoted=listing.id in promoted))
    if order == "newest":
        out.sort(key=lambda f: f.listing.published_at or f.listing.created_at or at, reverse=True)
    elif order == "popular":
        out.sort(key=lambda f: (f.listing.engagement, f.listing.views, f.score), reverse=True)
    elif order == "near":
        out.sort(key=lambda f: (f.distance_km if f.distance_km is not None else 1e9, -f.score))
    else:
        out.sort(key=lambda f: f.score, reverse=True)
    return out


def _grouped(found: list[Found]) -> list[Found]:
    by_id = {f.listing.id: f for f in found}
    out = []
    for lead, score, members in rules.group([(f.listing, f.score) for f in found]):
        f = by_id[lead.id]
        f.sellers = members if len(members) > 1 else []
        out.append(f)
    return out


def search(ctx: Context, q: e.Query, *, offset: int = 0, limit: int = 20, group: bool = False,
           order: str = "score") -> tuple[list[Found], int | None]:
    """A page of what matches, best first; answers the page and the offset of the next one (None at the end)."""
    if not 0 <= offset <= MAX_RESULTS or not 1 <= limit <= 100:
        raise Invalid(fields={"offset" if not 0 <= offset <= MAX_RESULTS else "limit": "out_of_range"})
    if len(q.text) > rules.MAX_QUERY:
        raise Invalid(fields={"text": "too_long"})
    if q.within_km and not 0 < q.within_km <= rules.MAX_RADIUS_KM:
        raise Invalid(fields={"within_km": "out_of_range"})
    _can_look(ctx, q)
    found = _ranked(ctx, q, order=order)
    if group:
        found = _grouped(found)
    page = found[offset:offset + limit]
    return page, (offset + limit if len(found) > offset + limit else None)


def suggest(ctx: Context, q: e.Query) -> list[str]:
    """Titles that start like what is typed, for suggestions as people type."""
    if not rules.words(q.text):
        return []
    _can_look(ctx, q)
    return store().listings.suggest(q, 8)


def featured(ctx: Context, where: str, scope: str = "") -> list[e.Listing]:
    """The live featured listings of a space, in their slots' order."""
    q = e.Query(space=where, scope=scope)
    _can_look(ctx, q)
    s = store()
    promos = sorted(s.promotions.live(q.space, q.scope, now()), key=lambda p: (p.position, p.created_at or now()))
    listings = s.listings.many([p.listing_id for p in promos])
    shown = {p.listing_id for p in s.publications.of_listings(list(listings))
             if p.space == q.space and p.scope == q.scope}
    return [listings[p.listing_id] for p in promos
            if p.listing_id in listings and p.listing_id in shown and listings[p.listing_id].status == e.ACTIVE]


def same_product(listing: e.Listing, where: str = e.MARKETPLACE) -> list[e.Listing]:
    """Live listings of the same product in a space, cheapest first: where else it is sold."""
    if not listing.group_key:
        return []
    found = store().listings.search(e.Query(space=where, limit=50, newest=True))
    found = [x for x, _ in found if x.group_key == listing.group_key]
    big = 10 ** 30
    return sorted(found, key=lambda x: x.price if x.price is not None else big)


def feed(ctx: Context, name: str, q: e.Query, *, listing: e.Listing | None = None, offset: int = 0,
         limit: int = 20) -> tuple[list[Found], int | None]:
    """A feed: ``new`` (newest first), ``popular`` (most engaged with), ``near`` (closest first), ``following``
    (from places the person follows), ``for_you`` (like what they saved), ``similar`` (like a listing)."""
    from siliconie.engagement.interface import api as engagement

    if name not in FEEDS:
        raise Invalid(fields={"feed": "invalid"})
    order = {"new": "newest", "popular": "popular", "near": "near"}.get(name, "score")
    if name == "near" and q.near is None:
        raise Invalid(fields={"latitude": "required"})
    if name in ("following", "for_you") and (ctx.actor.anonymous or ctx.actor.system):
        raise Forbidden(code="sign_in_first")
    if name == "following":
        places = [UUID(t) for t in engagement.following(ctx.actor.id, e.SHOP)]
        if not places:
            return [], None
        q.places, order = places, "newest"
    elif name == "for_you":
        learned = _learned(ctx, q, lambda r: r.for_person(ctx, 100), offset, limit)
        if learned is not None:
            return learned
        saved = store().listings.many([UUID(t) for t in engagement.bookmarked(ctx.actor.id, e.LISTING)])
        keys = _favourite_categories(list(saved.values()))
        if not keys:
            return feed(ctx, "popular", q, offset=offset, limit=limit)
        q.exclude = list(saved)
        return _merged(ctx, q, keys, offset, limit)
    elif name == "similar":
        if listing is None:
            raise Invalid(fields={"listing": "required"})
        q.exclude = [listing.id]
        learned = _learned(ctx, q, lambda r: r.similar(str(listing.id), 100), offset, limit)
        if learned is not None:
            return learned
        keys = [rules.category_key(listing.category)] if listing.category else []
        if not keys:
            q.text = " ".join(listing.tags[:3]) or listing.title
            q.text = " ".join(rules.words(q.text)[:1])
        else:
            return _merged(ctx, q, keys, offset, limit)
    return search(ctx, q, offset=offset, limit=limit, order=order)


def _learned(ctx: Context, q: e.Query, ask: Any, offset: int, limit: int) -> tuple[list[Found], int | None] | None:
    """Listings a recommender picked, in its order, filtered like any search. None when it picked nothing that can be
    shown here, so the feed falls back to its own way."""
    for recommender in recommenders():
        try:
            picked = [UUID(x) for x in ask(recommender)]
        except Exception:  # a recommender that fails must not take the feed down
            continue
        picked = [x for x in picked if x not in q.exclude]
        if not picked:
            continue
        _can_look(ctx, q)
        q.listings = picked
        order = {x: i for i, x in enumerate(picked)}
        found = sorted(_ranked(ctx, q), key=lambda f: order.get(f.listing.id, len(order)))
        if found:
            return found[offset:offset + limit], (offset + limit if len(found) > offset + limit else None)
    return None


def _favourite_categories(saved: list[e.Listing]) -> list[str]:
    count: dict[str, int] = {}
    for listing in saved:
        k = rules.category_key(listing.category)
        if k:
            count[k] = count.get(k, 0) + 1
    return [k for k, _ in sorted(count.items(), key=lambda kv: -kv[1])][:3]


def _merged(ctx: Context, q: e.Query, keys: list[str], offset: int, limit: int) -> tuple[list[Found], int | None]:
    _can_look(ctx, q)
    seen: dict[UUID, Found] = {}
    for k in keys:
        q.category = k
        for f in _ranked(ctx, q):
            if f.listing.id not in q.exclude and f.listing.id not in seen:
                seen[f.listing.id] = f
    found = sorted(seen.values(), key=lambda f: f.score, reverse=True)
    return found[offset:offset + limit], (offset + limit if len(found) > offset + limit else None)
