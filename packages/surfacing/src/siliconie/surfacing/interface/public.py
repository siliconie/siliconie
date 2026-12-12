"""Finding things, for anyone, signed in or not: search, suggestions as people type, feeds, featured listings,
a listing, a place's shop page and a collection. A community's listings are for its members."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, Limit, NotFound, query

from ..application import finding, listings, places
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain import rules
from . import shapes

LOOK = "surfacing.public"
LOOK_LIMIT = (Limit(240, 60, per="address"),)


@dataclass
class Search:
    space: str = "marketplace"
    scope: str = ""  # the community's id, in a community
    text: str = ""
    kinds: list[str] = field(default_factory=list)
    category: str = ""  # a path such as "Food / Grains", with what is under it
    places: list[UUID] = field(default_factory=list)
    currency: str = ""
    price_from: str = ""
    price_to: str = ""
    available: bool = False  # only what can be had now
    attributes: dict[str, Any] = field(default_factory=dict)
    latitude: float | None = None
    longitude: float | None = None
    within_km: float = 0
    group: bool = False  # the same product from several places as one result
    offset: int = 0
    limit: int = 20


def _query(data: Any) -> e.Query:
    with refusals():
        near = rules.location(data.latitude, data.longitude)
        price_from = rules.money(data.price_from, "price_from")
        price_to = rules.money(data.price_to, "price_to")
    if not isinstance(data.attributes, dict) or len(data.attributes) > 10:
        raise Invalid(fields={"attributes": "invalid"})
    category = data.category.replace(" / ", "/").split("/") if data.category else []
    return e.Query(space=data.space, scope=str(data.scope or ""), text=data.text, kinds=data.kinds[:10],
                   category=rules.category_key(category), places=data.places[:50],
                   currency=data.currency.upper()[:3], price_from=price_from, price_to=price_to,
                   available=data.available, attributes=data.attributes,
                   near=near if near[0] is not None else None, within_km=float(data.within_km or 0))


def _page(found: list, nxt: int | None) -> dict[str, Any]:
    return {"items": [shapes.found(f) for f in found], "next": nxt}


@query("surfacing.search", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def search(ctx: Context, data: Search) -> dict[str, Any]:
    """What matches, best first: by the words (allowing for typos), then freshness, what people did with it, how
    often it is opened, whether it can be had now and whether it is featured. Filters narrow it down; with a place
    on the map, each result says how far it is."""
    found, nxt = finding.search(ctx, _query(data), offset=data.offset, limit=data.limit, group=data.group)
    return _page(found, nxt)


@dataclass
class Typed:
    text: str
    space: str = "marketplace"
    scope: str = ""


@query("surfacing.suggest", permission=LOOK, anonymous=True, limits=(Limit(600, 60, per="address"),))
def suggest(ctx: Context, data: Typed) -> dict[str, Any]:
    """Titles that start like what is typed."""
    return {"items": finding.suggest(ctx, e.Query(space=data.space, scope=str(data.scope or ""),
                                                  text=data.text[:rules.MAX_QUERY]))}


@dataclass
class Feed(Search):
    feed: str = "new"  # new, popular, near, following, for_you or similar
    listing: UUID | None = None  # for similar


@query("surfacing.feed", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def feed(ctx: Context, data: Feed) -> dict[str, Any]:
    """A feed: new, popular, near (needs a place on the map), following (places you follow) and for_you (like
    what you saved) for people signed in, and similar (to a listing)."""
    listing = None
    if data.listing is not None:
        listing = listings.find(ctx, data.listing, own=False)
        if not listings.visible(ctx, listing):
            raise NotFound(code="listing_not_found")
    q = _query(data)
    if data.feed == "near" and q.near is not None and not q.within_km:
        q.within_km = 50
    found, nxt = finding.feed(ctx, data.feed, q, listing=listing, offset=data.offset, limit=data.limit)
    return _page(found, nxt)


@dataclass
class InSpace:
    space: str = "marketplace"
    scope: str = ""


@query("surfacing.featured", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def featured(ctx: Context, data: InSpace) -> dict[str, Any]:
    """The space's featured listings, in their slots' order."""
    return {"items": [shapes.brief(x, promoted=True)
                      for x in finding.featured(ctx, data.space, str(data.scope or ""))]}


@dataclass
class ById:
    id: UUID


@query("surfacing.listing.open", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def listing_open(ctx: Context, data: ById) -> dict[str, Any]:
    """A listing, with its shop and where else the same product is sold. Opening it is counted."""
    x = listings.find(ctx, data.id, own=False)
    if not listings.visible(ctx, x):
        raise NotFound(code="listing_not_found")
    s = store()
    staff = listings.is_staff(ctx, x)
    if not staff:
        s.listings.viewed(x.id)
    out = shapes.listing(x, s.publications.of_listing(x.id), staff=staff)
    shop = places.storefront(x.container_id)
    out["shop"] = {"place": shop.container_id, "name": shop.name, "city": shop.city}
    others = [o for o in finding.same_product(x) if o.id != x.id]
    out["elsewhere"] = [shapes.brief(o) for o in others[:10]]
    return out


@dataclass
class ByPlace:
    id: UUID  # the place
    offset: int = 0
    limit: int = 20
    text: str = ""


@query("surfacing.storefront.open", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def storefront_open(ctx: Context, data: ByPlace) -> dict[str, Any]:
    """A place's shop page: who they are, their collections and their listings (newest first, or matching the
    words given)."""
    from siliconie.container.interface import api as containers

    there = containers.container_of(data.id)
    shop = places.storefront(data.id)
    if there is None or not there.active or not shop.active:
        raise NotFound(code="storefront_not_found")
    q = e.Query(space=e.STOREFRONT, places=[data.id], text=data.text)
    found, nxt = finding.search(ctx, q, offset=data.offset, limit=data.limit,
                                order="score" if data.text else "newest")
    s = store()
    live = [c for c in places.collections(data.id, active_only=True)]
    members = s.listings.many([i for c in live for i in c.listings])
    return {**shapes.storefront(shop), "collections": [shapes.collection(c, members) for c in live],
            "listings": [shapes.found(f) for f in found], "next": nxt}


@query("surfacing.collection.open", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def collection_open(ctx: Context, data: ById) -> dict[str, Any]:
    """A place's or the platform's collection, with its live listings."""
    found = store().collections.get(data.id)
    if found is None or not found.active:
        raise NotFound(code="collection_not_found")
    members = store().listings.many(found.listings)
    visible = {i: x for i, x in members.items() if listings.visible(ctx, x) and x.status == e.ACTIVE}
    return shapes.collection(found, visible)


OPERATIONS = [search, suggest, feed, featured, listing_open, storefront_open, collection_open]
