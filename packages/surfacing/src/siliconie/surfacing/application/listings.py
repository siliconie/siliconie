"""Listings: making one from something another package owns, keeping its snapshot fresh, showing it in spaces,
withdrawing it, and curators taking it down. A listing never changes what it shows by hand: the source says."""
from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound, allowed
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import now, refusals, require_entitled, source, space, store

LIST = "surfacing.list"
CURATE = "surfacing.curate"
PICTURE = "surfacing.picture"
PICTURE_LIMITS = (5, ["image/*"])
VIDEO = "surfacing.video"
VIDEO_LIMITS = (200, ["video/*"])


def new_id() -> UUID:
    return uuid4()


def find(ctx: Context, listing_id: Any, *, own: bool = True) -> e.Listing:
    """A listing; ``own``: of this place."""
    try:
        found = store().listings.get(UUID(str(listing_id)))
    except ValueError:
        found = None
    if found is None or (own and found.container_id != ctx.container.id):
        raise NotFound(code="listing_not_found")
    return found


def _apply(listing: e.Listing, snap: e.Snapshot) -> None:
    listing.title = rules.text(snap.title, "title", rules.MAX_TEXT) or listing.title
    listing.kind = snap.kind[:40]
    listing.summary = str(snap.summary or "")[:2000]
    listing.pictures = [str(p) for p in snap.pictures][:rules.MAX_PICTURES]
    listing.media = rules.source_media(snap.media)
    listing.currency = snap.currency[:3]
    listing.price, listing.price_to = snap.price, snap.price_to
    listing.category = [rules.text(c, "category", rules.MAX_TEXT) for c in snap.category if c][:8]
    listing.tags = rules.tags(snap.tags)
    listing.brand, listing.unit, listing.barcode = snap.brand[:100], snap.unit[:40], snap.barcode[:64]
    listing.attributes = dict(snap.attributes or {})
    listing.available = snap.available
    listing.link, listing.action = snap.link[:300], dict(snap.action or {})
    listing.group_key = rules.group_key(listing.barcode, listing.title, listing.brand, listing.unit)


def _where(listing: e.Listing) -> None:
    """Listings are where their place's shop is."""
    shop = store().storefronts.get(listing.container_id)
    listing.city = shop.city if shop else ""
    listing.latitude = shop.latitude if shop else None
    listing.longitude = shop.longitude if shop else None


def _snapshot(listing_or_type: Any, source_id: str = "") -> e.Snapshot | None:
    if isinstance(listing_or_type, e.Listing):
        return source(listing_or_type.source_type).snapshot(listing_or_type.source_id)
    return source(listing_or_type).snapshot(source_id)


def make(ctx: Context, source_type: str, source_id: str, spaces: list[dict[str, Any]] | None = None, *,
         publish: bool = True) -> e.Listing:
    """List something of this place. Making it again answers the listing it already has."""
    require_entitled(ctx)
    owner = source(source_type)
    source_id = rules.text(source_id, "source_id", 100, required=True)
    snap = owner.snapshot(source_id)
    if snap is None or snap.place != ctx.container.id:
        raise NotFound(code="source_not_found")
    if not (ctx.actor.system or owner.can_list(ctx, source_id)):
        raise Forbidden(code="cannot_list")
    s = store()
    found = s.listings.of_source(source_type, source_id)
    if found is None:
        at = now()
        found = e.Listing(id=new_id(), container_id=ctx.container.id, source_type=source_type, source_id=source_id,
                          created_by=None if ctx.actor.system else ctx.actor.id, created_at=at, updated_at=at)
        with refusals():
            _apply(found, snap)
        _where(found)
        s.listings.add(found)
    if publish:
        for where in spaces if spaces is not None else [{"space": e.STOREFRONT}]:
            found = publish_to(ctx, found, where.get("space", ""), where.get("scope", ""), snap=snap)
    return found


def publish_to(ctx: Context, listing: e.Listing, where: str, scope: Any = "", *,
               snap: e.Snapshot | None = None) -> e.Listing:
    """Show a listing in a space; showing it there again changes nothing."""
    require_entitled(ctx)
    with refusals():
        code = rules.space(where)
    shown_in = space(code)
    scope = str(scope or "").strip() if shown_in.scoped else ""
    if shown_in.scoped and not scope:
        raise Invalid(fields={"scope": "required"})
    if listing.status == e.REMOVED:
        raise Conflict(code="listing_taken_down")
    snap = snap if snap is not None else _snapshot(listing)
    if snap is None or not snap.listable:
        raise Conflict(code="source_not_listable")
    if not (ctx.actor.system or shown_in.can_publish(ctx, listing, scope)):
        raise Forbidden(code="cannot_publish_here")
    s = store()
    if not any(p.space == code and p.scope == scope for p in s.publications.of_listing(listing.id)):
        s.publications.add(e.Publication(id=new_id(), listing_id=listing.id, container_id=listing.container_id,
                                         space=code, scope=scope, by=None if ctx.actor.system else ctx.actor.id,
                                         created_at=now()))
        ctx.emit(ev.ListingPublished(listing=listing.id, container=listing.container_id, space=code, scope=scope))
    if listing.status != e.ACTIVE:
        listing.status = e.ACTIVE
        listing.published_at = listing.published_at or now()
        listing.updated_at = now()
        s.listings.save(listing)
        ctx.emit(ev.ListingChanged(listing=listing.id, container=listing.container_id, status=listing.status))
    return listing


def withdraw(ctx: Context, listing: e.Listing, where: str, scope: Any = "") -> e.Listing:
    """Stop showing a listing in a space. A listing shown nowhere goes back to being a draft."""
    s = store()
    gone = [p for p in s.publications.of_listing(listing.id) if p.space == where and p.scope == str(scope or "")]
    if gone:
        s.publications.delete([p.id for p in gone])
        ctx.emit(ev.ListingWithdrawn(listing=listing.id, container=listing.container_id, space=where,
                                     scope=str(scope or "")))
    if not s.publications.of_listing(listing.id) and listing.status == e.ACTIVE:
        listing.status, listing.updated_at = e.DRAFT, now()
        s.listings.save(listing)
        ctx.emit(ev.ListingChanged(listing=listing.id, container=listing.container_id, status=listing.status))
    return listing


def refresh_listing(ctx: Context, listing: e.Listing) -> e.Listing:
    """Read the source again. A thing that may no longer be shown (such as an archived item) is hidden until it
    may be again; a thing that is gone takes its listing with it."""
    snap = _snapshot(listing)
    if snap is None:
        remove(ctx, listing)
        return listing
    before = (listing.status, listing.title, listing.price, listing.available, listing.pictures)
    with refusals():
        _apply(listing, snap)
    _where(listing)
    s = store()
    if not snap.listable and listing.status == e.ACTIVE:
        listing.status = e.ARCHIVED
    elif snap.listable and listing.status == e.ARCHIVED and s.publications.of_listing(listing.id):
        listing.status = e.ACTIVE
    listing.updated_at = now()
    s.listings.save(listing)
    if before != (listing.status, listing.title, listing.price, listing.available, listing.pictures):
        ctx.emit(ev.ListingChanged(listing=listing.id, container=listing.container_id, status=listing.status))
    return listing


def refresh(source_type: str, source_id: Any) -> e.Listing | None:
    """The source's thing changed: bring its listing up to date, if it has one."""
    found = store().listings.of_source(source_type, str(source_id))
    if found is None:
        return None
    with system_context(found.container_id) as ctx:
        return refresh_listing(ctx, found)


def auto_list(there: Context, source_type: str, source_id: Any) -> e.Listing | None:
    """The source's thing may now be listed (such as an item just published): refresh its listing, or, where the
    place lists things on its own (``surfacing.auto_list``) and is licensed to, make one in its shop."""
    from .ports import entitled

    found = store().listings.of_source(source_type, str(source_id))
    if found is not None:
        return refresh_listing(there, found)
    if not (there.settings("surfacing.auto_list") and entitled(there)):
        return None
    spaces = [{"space": e.STOREFRONT}]
    if there.settings("surfacing.auto_marketplace"):
        spaces.append({"space": e.MARKETPLACE})
    try:
        return make(there, source_type, str(source_id), spaces)
    except (NotFound, Forbidden):
        return None


def remove(ctx: Context, listing: e.Listing) -> None:
    """Remove a listing for good, from every space, collection and featured slot."""
    s = store()
    for p in s.publications.of_listing(listing.id):
        ctx.emit(ev.ListingWithdrawn(listing=listing.id, container=listing.container_id, space=p.space,
                                     scope=p.scope))
    s.publications.delete([p.id for p in s.publications.of_listing(listing.id)])
    for c in s.collections.holding(listing.id):
        c.listings = [x for x in c.listings if x != listing.id]
        s.collections.save(c)
    for promo in s.promotions.of_listing(listing.id):
        s.promotions.delete(promo.id)
    s.listings.delete(listing.id)
    from siliconie.engagement.interface import api as engagement

    engagement.forget(e.LISTING, listing.id)


def forget(source_type: str, source_id: Any) -> bool:
    """The source's thing was deleted: remove its listing."""
    found = store().listings.of_source(source_type, str(source_id))
    if found is None:
        return False
    with system_context(found.container_id) as ctx:
        remove(ctx, found)
    return True


def take_down(ctx: Context, listing: e.Listing, reason: str) -> e.Listing:
    """A curator hides a listing everywhere, saying why. The place sees the reason; nobody else sees the listing."""
    with refusals():
        reason = rules.text(reason, "reason", 500, required=True)
    if listing.status == e.REMOVED:
        raise Conflict(code="listing_taken_down")
    listing.status, listing.reason, listing.updated_at = e.REMOVED, reason, now()
    store().listings.save(listing)
    ctx.emit(ev.ListingTakenDown(listing=listing.id, container=listing.container_id, reason=reason))
    return listing


def restore(ctx: Context, listing: e.Listing) -> e.Listing:
    """A curator puts back a listing they took down."""
    if listing.status != e.REMOVED:
        raise Conflict(code="listing_not_taken_down")
    listing.status = e.ACTIVE if store().publications.of_listing(listing.id) else e.DRAFT
    listing.reason, listing.updated_at = "", now()
    store().listings.save(listing)
    with system_context(listing.container_id) as there:
        refresh_listing(there, listing)
    ctx.emit(ev.ListingChanged(listing=listing.id, container=listing.container_id, status=listing.status))
    return listing


def is_staff(ctx: Context, listing: e.Listing) -> bool:
    """Do they look after the listing's place?"""
    import dataclasses

    from siliconie.kernel import registry

    if ctx.actor.system:
        return True
    if ctx.container.id == listing.container_id:
        return allowed(ctx, LIST)
    there = registry.one("kernel.container_directory").resolve(listing.container_id)
    return there is not None and allowed(dataclasses.replace(ctx, container=there), LIST)


def visible(ctx: Context, listing: e.Listing) -> bool:
    """May they see the listing: live in a space they may look in, or their place's own?"""
    if is_staff(ctx, listing):
        return True
    if listing.status != e.ACTIVE:
        return False
    for p in store().publications.of_listing(listing.id):
        try:
            if space(p.space).can_see(ctx, p.scope):
                return True
        except Invalid:
            continue
    return False


def rescore(listing_id: Any) -> None:
    """What people did with a listing changed: weigh it again."""
    from siliconie.engagement.interface import api as engagement

    s = store()
    try:
        found = s.listings.get(UUID(str(listing_id)))
    except ValueError:
        return
    if found is None:
        return
    with system_context(found.container_id) as ctx:
        state = engagement.state(ctx, e.LISTING, [found.id], ["counts", "rating"]).get(str(found.id)) or {}
    rating = state.get("rating") or {}
    found.ratings = int(rating.get("count") or 0)
    average = rating.get("average")
    from decimal import Decimal

    found.rating = Decimal(str(average)).quantize(Decimal("0.01")) if average not in (None, "") else None
    found.engagement = rules.engagement_score(state.get("counts") or {}, found.ratings)
    s.listings.save(found)


def picture_upload(ctx: Context, name: str, content_type: str, size: int) -> tuple[dict, dict]:
    from siliconie.storage.interface import api as storage

    require_entitled(ctx)
    return storage.start(ctx, name, content_type, size, purpose=PICTURE, person=ctx.actor.id,
                         default=PICTURE_LIMITS)


def media_upload(ctx: Context, name: str, content_type: str, size: int) -> tuple[dict, dict]:
    """A picture or a video for the shop page or a listing's branding, each kind with its own limits."""
    from siliconie.storage.interface import api as storage

    require_entitled(ctx)
    video = str(content_type or "").lower().startswith("video/")
    return storage.start(ctx, name, content_type, size, purpose=VIDEO if video else PICTURE, person=ctx.actor.id,
                         default=VIDEO_LIMITS if video else PICTURE_LIMITS)


def checked_media(ctx: Context, given: Any, field: str = "media") -> list[dict[str, Any]]:
    """Branding media: this place's finished uploads for the shop (surfacing.media.upload), or its items' own."""
    from siliconie.storage.interface import api as storage

    with refusals():
        found = rules.media(given, field)
    for m in found:
        f = storage.file(ctx, UUID(m["file"]))
        if f is None or f["status"] != "ready" or f["purpose"] not in (PICTURE, VIDEO, "inventory.picture",
                                                                        "inventory.video"):
            raise Invalid(fields={field: "not_found"})
        m["kind"] = rules.VIDEO if f["purpose"].endswith(".video") else rules.IMAGE
    return found


def brand(ctx: Context, listing: e.Listing, given: Any) -> e.Listing:
    """Set a listing's own branding media, shown with what its source shows."""
    require_entitled(ctx)
    listing.branding = checked_media(ctx, given, "branding")
    listing.updated_at = now()
    store().listings.save(listing)
    return listing


def finish_upload(ctx: Context, file_id: UUID) -> dict[str, Any]:
    from siliconie.storage.interface import api as storage

    f = storage.file(ctx, file_id)
    if f is None or f["purpose"] not in (PICTURE, VIDEO) or f["created_by"] != ctx.actor.id:
        raise NotFound(code="file_not_found")
    return storage.finish(ctx, f["id"])


__all__ = ["CURATE", "LIST", "auto_list", "find", "forget", "make", "publish_to", "refresh",
           "refresh_listing", "remove", "rescore", "restore", "take_down", "visible", "withdraw"]
