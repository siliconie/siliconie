"""Surfacing for a place's staff (``manage``): its listings and where they are shown, its shop page and its
collections. Listing needs the place's ``surfacing`` licence; looking does not."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, Page, command, page_of, query

from ..application import listings, places
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
LIST = listings.LIST
PERMISSIONS = [LIST]


@dataclass
class Nothing:
    pass


@dataclass
class ById:
    id: UUID


def _listing(ctx: Context, x) -> dict[str, Any]:
    return shapes.listing(x, store().publications.of_listing(x.id), staff=True)


@dataclass
class ListingFilter(Page):
    status: str = ""
    text: str = ""


@query("surfacing.listing.list", permission=LIST, audiences=MANAGE)
def listing_list(ctx: Context, data: ListingFilter) -> dict[str, Any]:
    """The place's listings, filtered by status (draft, active, archived, removed) or by words in the title."""
    return page_of(ctx, lambda after, limit: store().listings.of_place(ctx.container.id, after, limit,
                                                                        status=data.status, text=data.text[:100]),
                   data, lambda x: _listing(ctx, x))


@query("surfacing.listing.show", permission=LIST, audiences=MANAGE)
def listing_show(ctx: Context, data: ById) -> dict[str, Any]:
    x = listings.find(ctx, data.id)
    out = _listing(ctx, x)
    out["collections"] = [{"id": c.id, "title": c.title} for c in store().collections.holding(x.id)
                          if c.container_id == ctx.container.id]
    return out


@dataclass
class NewListing:
    source_type: str
    source_id: str
    spaces: list[dict[str, Any]] | None = None  # [{"space": "marketplace"}, {"space": "community", "scope": id}]
    publish: bool = True  # show it straight away; the place's shop when no spaces are given


@command("surfacing.listing.create", permission=LIST, audiences=MANAGE)
def listing_create(ctx: Context, data: NewListing) -> dict[str, Any]:
    """List something of the place, such as an item (``inventory.item``). Listing it again answers the listing
    it already has, shown in any new spaces."""
    return _listing(ctx, listings.make(ctx, data.source_type, data.source_id, data.spaces, publish=data.publish))


@dataclass
class Where:
    id: UUID
    space: str
    scope: str = ""


@command("surfacing.listing.publish", permission=LIST, audiences=MANAGE)
def listing_publish(ctx: Context, data: Where) -> dict[str, Any]:
    """Show a listing in a space: ``marketplace``, ``storefront``, or ``community`` with the community's id."""
    return _listing(ctx, listings.publish_to(ctx, listings.find(ctx, data.id), data.space, data.scope))


@command("surfacing.listing.withdraw", permission=LIST, audiences=MANAGE)
def listing_withdraw(ctx: Context, data: Where) -> dict[str, Any]:
    """Stop showing a listing in a space; shown nowhere, it goes back to being a draft."""
    return _listing(ctx, listings.withdraw(ctx, listings.find(ctx, data.id), data.space, data.scope))


@command("surfacing.listing.refresh", permission=LIST, audiences=MANAGE)
def listing_refresh(ctx: Context, data: ById) -> dict[str, Any]:
    """Read the listed thing again now."""
    return _listing(ctx, listings.refresh_listing(ctx, listings.find(ctx, data.id)))


@command("surfacing.listing.remove", permission=LIST, audiences=MANAGE)
def listing_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Remove a listing for good; what it listed is untouched."""
    listings.remove(ctx, listings.find(ctx, data.id))
    return {"removed": True}


# The shop page.

@query("surfacing.storefront.show", permission=LIST, audiences=MANAGE)
def storefront_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    return shapes.storefront(places.storefront(ctx.container.id))


@dataclass
class ShopFields:
    name: str | None = None
    about: str | None = None
    picture: str | None = None  # a file uploaded with surfacing.picture.upload
    city: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    active: bool | None = None
    media: list[dict[str, Any]] | None = None  # banners, a logo, videos: [{"file", "caption", "alt"}]


@command("surfacing.storefront.update", permission=LIST, audiences=MANAGE)
def storefront_update(ctx: Context, data: ShopFields) -> dict[str, Any]:
    """Change the shop page. Its city and place on the map go to every listing, for "near me"."""
    given = {k: v for k, v in data.__dict__.items() if v is not None}
    if data.latitude is not None or data.longitude is not None:
        given["latitude"], given["longitude"] = data.latitude, data.longitude
    return shapes.storefront(places.update_storefront(ctx, given))


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@command("surfacing.picture.upload", permission=LIST, audiences=MANAGE)
def picture_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading the shop page's picture; send its bytes where this says, then finish it."""
    f, target = listings.picture_upload(ctx, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@command("surfacing.media.upload", permission=LIST, audiences=MANAGE)
def media_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a picture or a video for the shop page or a listing's branding; then finish it."""
    f, target = listings.media_upload(ctx, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@dataclass
class Branding:
    id: UUID
    media: list[dict[str, Any]]  # [{"file", "caption", "alt", "match": {"colour": "Red"}}], in order


@command("surfacing.listing.branding", permission=LIST, audiences=MANAGE)
def listing_branding(ctx: Context, data: Branding) -> dict[str, Any]:
    """Set a listing's own pictures and videos, shown with its source's: banners, a promo video, photos in use.
    ``match`` ties one to the variants it is for, as an item's media do."""
    return _listing(ctx, listings.brand(ctx, listings.find(ctx, data.id), data.media))


@dataclass
class ByFile:
    file: UUID


@command("surfacing.upload.finish", permission=LIST, audiences=MANAGE)
def upload_finish(ctx: Context, data: ByFile) -> dict[str, Any]:
    return listings.finish_upload(ctx, data.file)


# Collections.

def _collection(c) -> dict[str, Any]:
    return shapes.collection(c, store().listings.many(c.listings), live_only=False)


@query("surfacing.collection.list", permission=LIST, audiences=MANAGE)
def collection_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.collection(c) for c in places.collections(ctx.container.id)]}


@dataclass
class CollectionFields:
    title: str | None = None
    about: str | None = None
    listings: list[UUID] | None = None  # in the order shown
    active: bool | None = None
    position: int | None = None


@command("surfacing.collection.create", permission=LIST, audiences=MANAGE)
def collection_create(ctx: Context, data: CollectionFields) -> dict[str, Any]:
    """Put some of the place's listings together, such as "New this week", for its shop page."""
    return _collection(places.make_collection(ctx, ctx.container.id, data.__dict__))


@dataclass
class CollectionChange(CollectionFields):
    id: UUID | None = None


@command("surfacing.collection.update", permission=LIST, audiences=MANAGE)
def collection_update(ctx: Context, data: CollectionChange) -> dict[str, Any]:
    if data.id is None:
        raise NotFound(code="collection_not_found")
    found = places.collection(ctx, data.id, ctx.container.id)
    return _collection(places.change_collection(ctx, found, data.__dict__))


@command("surfacing.collection.remove", permission=LIST, audiences=MANAGE)
def collection_remove(ctx: Context, data: ById) -> dict[str, Any]:
    store().collections.delete(places.collection(ctx, data.id, ctx.container.id).id)
    return {"removed": True}


OPERATIONS = [listing_list, listing_show, listing_create, listing_publish, listing_withdraw, listing_refresh,
              listing_remove, listing_branding, storefront_show, storefront_update, picture_upload, media_upload,
              upload_finish, collection_list,
              collection_create, collection_update, collection_remove]
