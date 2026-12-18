"""Places' shop pages, collections put together by hand (a place's or the platform's), and featured slots."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Invalid, NotFound

from ..domain import entities as e
from ..domain import rules
from .ports import now, refusals, require_entitled, space, store
from .listings import PICTURE


def storefront(place: UUID) -> e.Storefront:
    """A place's shop page; a place that never set one has a plain one named after it."""
    from siliconie.container.interface import api as containers

    found = store().storefronts.get(place)
    if found is not None:
        return found
    there = containers.container_of(place)
    return e.Storefront(container_id=place, name=there.display_name or there.name if there else "")


def _picture(ctx: Context, given: Any) -> str:
    from siliconie.storage.interface import api as storage

    if given in (None, ""):
        return ""
    try:
        fid = UUID(str(given))
    except ValueError:
        raise Invalid(fields={"picture": "invalid"}) from None
    f = storage.file(ctx, fid)
    if f is None or f["purpose"] != PICTURE or f["status"] != "ready":
        raise Invalid(fields={"picture": "not_found"})
    return str(fid)


def update_storefront(ctx: Context, given: dict[str, Any]) -> e.Storefront:
    """Change the place's shop page. Its city and place on the map go to all its listings, for "near me"."""
    require_entitled(ctx)
    shop = storefront(ctx.container.id)
    with refusals():
        if "name" in given and given["name"] is not None:
            shop.name = rules.text(given["name"], "name", 120, required=True)
        if "about" in given and given["about"] is not None:
            shop.about = rules.text(given["about"], "about", 2000)
        if "city" in given and given["city"] is not None:
            shop.city = rules.text(given["city"], "city", 80)
        if "latitude" in given or "longitude" in given:
            shop.latitude, shop.longitude = rules.location(given.get("latitude"), given.get("longitude"))
    if "picture" in given and given["picture"] is not None:
        shop.picture = _picture(ctx, given["picture"])
    if "active" in given and given["active"] is not None:
        shop.active = bool(given["active"])
    if "media" in given and given["media"] is not None:
        from .listings import checked_media

        shop.media = checked_media(ctx, given["media"])
    shop.updated_at = now()
    s = store()
    s.storefronts.save(shop)
    after = None
    while True:
        batch = s.listings.of_place(ctx.container.id, after, 500)
        for listing in batch:
            if (listing.city, listing.latitude, listing.longitude) != (shop.city, shop.latitude, shop.longitude):
                listing.city, listing.latitude, listing.longitude = shop.city, shop.latitude, shop.longitude
                s.listings.save(listing)
        if len(batch) < 500:
            break
        after = str(batch[-1].id)
    return shop


# Collections.

def collections(place: UUID | None, *, active_only: bool = False) -> list[e.Collection]:
    found = store().collections.of_place(place)
    return [c for c in found if c.active] if active_only else found


def collection(ctx: Context, collection_id: Any, place: UUID | None) -> e.Collection:
    try:
        found = store().collections.get(UUID(str(collection_id)))
    except ValueError:
        found = None
    if found is None or found.container_id != place:
        raise NotFound(code="collection_not_found")
    return found


def _members(given: Any, place: UUID | None) -> list[UUID]:
    if given is None:
        return []
    if not isinstance(given, list) or len(given) > rules.MAX_COLLECTION:
        raise Invalid(fields={"listings": "too_many" if isinstance(given, list) else "invalid"})
    ids: list[UUID] = []
    for raw in given:
        try:
            ids.append(UUID(str(raw)))
        except ValueError:
            raise Invalid(fields={"listings": "invalid"}) from None
    ids = list(dict.fromkeys(ids))
    found = store().listings.many(ids)
    for i in ids:
        listing = found.get(i)
        if listing is None or (place is not None and listing.container_id != place):
            raise Invalid(fields={"listings": "listing_not_found"})
    return ids


def make_collection(ctx: Context, place: UUID | None, given: dict[str, Any]) -> e.Collection:
    """A collection of the place's listings, or (``place`` None) of any listings, made by a curator."""
    if place is not None:
        require_entitled(ctx)
    s = store()
    if len(s.collections.of_place(place)) >= rules.MAX_COLLECTIONS:
        raise Conflict(code="too_many_collections")
    with refusals():
        title = rules.text(given.get("title"), "title", 120, required=True)
        about = rules.text(given.get("about"), "about", 1000)
    at = now()
    found = e.Collection(id=uuid4(), container_id=place, title=title, about=about,
                         listings=_members(given.get("listings"), place), position=int(given.get("position") or 0),
                         created_at=at, updated_at=at)
    s.collections.add(found)
    return found


def change_collection(ctx: Context, found: e.Collection, given: dict[str, Any]) -> e.Collection:
    with refusals():
        if given.get("title") is not None:
            found.title = rules.text(given["title"], "title", 120, required=True)
        if given.get("about") is not None:
            found.about = rules.text(given["about"], "about", 1000)
    if given.get("listings") is not None:
        found.listings = _members(given["listings"], found.container_id)
    if given.get("active") is not None:
        found.active = bool(given["active"])
    if given.get("position") is not None:
        found.position = int(given["position"])
    found.updated_at = now()
    store().collections.save(found)
    return found


# Featured slots.

def _when(value: Any, field: str) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        found = value
    else:
        try:
            found = datetime.fromisoformat(str(value))
        except ValueError:
            raise Invalid(fields={field: "invalid_date"}) from None
    if found.tzinfo is None:
        raise Invalid(fields={field: "invalid_date"})
    return found


def promote(ctx: Context, given: dict[str, Any]) -> e.Promotion:
    """Feature a live listing in a space for a while."""
    from .listings import find

    listing = find(ctx, given.get("listing"), own=False)
    with refusals():
        code = rules.space(given.get("space") or e.MARKETPLACE)
    where = space(code)
    scope = str(given.get("scope") or "") if where.scoped else ""
    if where.scoped and not scope:
        raise Invalid(fields={"scope": "required"})
    if listing.status != e.ACTIVE or not any(p.space == code and p.scope == scope
                                             for p in store().publications.of_listing(listing.id)):
        raise Conflict(code="listing_not_in_space")
    starts, ends = _when(given.get("starts_at"), "starts_at"), _when(given.get("ends_at"), "ends_at")
    if starts and ends and ends <= starts:
        raise Invalid(fields={"ends_at": "before_start"})
    with refusals():
        note = rules.text(given.get("note"), "note", 300)
    found = e.Promotion(id=uuid4(), listing_id=listing.id, space=code, scope=scope, starts_at=starts or now(),
                        ends_at=ends, position=int(given.get("position") or 0), note=note, by=ctx.actor.id,
                        created_at=now())
    store().promotions.add(found)
    return found


def promotion(promotion_id: Any) -> e.Promotion:
    try:
        found = store().promotions.get(UUID(str(promotion_id)))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="promotion_not_found")
    return found


def change_promotion(ctx: Context, found: e.Promotion, given: dict[str, Any]) -> e.Promotion:
    if "starts_at" in given and given["starts_at"] is not None:
        found.starts_at = _when(given["starts_at"], "starts_at")
    if "ends_at" in given:
        found.ends_at = _when(given["ends_at"], "ends_at")
    if found.starts_at and found.ends_at and found.ends_at <= found.starts_at:
        raise Invalid(fields={"ends_at": "before_start"})
    if given.get("position") is not None:
        found.position = int(given["position"])
    if given.get("note") is not None:
        with refusals():
            found.note = rules.text(given["note"], "note", 300)
    store().promotions.save(found)
    return found
