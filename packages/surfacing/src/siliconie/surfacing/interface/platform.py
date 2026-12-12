"""Surfacing for the platform's curators (``platform``): featured slots, the platform's own collections, and taking
listings down."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, Page, command, page_of, query

from ..application import listings, places
from ..application.ports import store
from . import shapes

PLATFORM = ["platform"]
CURATE = listings.CURATE
PERMISSIONS = [CURATE]


@dataclass
class Nothing:
    pass


@dataclass
class ById:
    id: UUID


@dataclass
class AllListings(Page):
    status: str = ""


@query("surfacing.listing.all", permission=CURATE, audiences=PLATFORM)
def listing_all(ctx: Context, data: AllListings) -> dict[str, Any]:
    """Every place's listings, filtered by status."""
    def fetch(after: str | None, limit: int) -> list:
        found = store().listings.all_ids(UUID(after) if after else None, limit * 4 if data.status else limit)
        return [x for x in found if not data.status or x.status == data.status][:limit]

    return page_of(ctx, fetch, data, lambda x: shapes.listing(x, store().publications.of_listing(x.id), staff=True))


@dataclass
class TakeDown:
    id: UUID
    reason: str


@command("surfacing.listing.take_down", permission=CURATE, audiences=PLATFORM)
def take_down(ctx: Context, data: TakeDown) -> dict[str, Any]:
    """Hide a listing everywhere, saying why; the place sees the reason."""
    x = listings.take_down(ctx, listings.find(ctx, data.id, own=False), data.reason)
    return shapes.listing(x, store().publications.of_listing(x.id), staff=True)


@command("surfacing.listing.restore", permission=CURATE, audiences=PLATFORM)
def restore(ctx: Context, data: ById) -> dict[str, Any]:
    x = listings.restore(ctx, listings.find(ctx, data.id, own=False))
    return shapes.listing(x, store().publications.of_listing(x.id), staff=True)


# Featured slots.

@dataclass
class InSpace:
    space: str = "marketplace"
    scope: str = ""


@query("surfacing.promotion.list", permission=CURATE, audiences=PLATFORM)
def promotion_list(ctx: Context, data: InSpace) -> dict[str, Any]:
    """A space's featured slots, live, coming and past."""
    s = store()
    found = s.promotions.of_space(data.space, data.scope)
    owners = s.listings.many([p.listing_id for p in found])
    return {"items": [shapes.promotion(p, owners.get(p.listing_id)) for p in found]}


@dataclass
class NewPromotion:
    listing: UUID
    space: str = "marketplace"
    scope: str = ""
    starts_at: datetime | None = None  # now, when not given
    ends_at: datetime | None = None  # for good, when not given
    position: int = 0
    note: str = ""


@command("surfacing.promotion.create", permission=CURATE, audiences=PLATFORM)
def promotion_create(ctx: Context, data: NewPromotion) -> dict[str, Any]:
    """Feature a listing shown in a space, first in its results and in its featured row, for a while."""
    p = places.promote(ctx, data.__dict__)
    return shapes.promotion(p, store().listings.get(p.listing_id))


@dataclass
class PromotionChange:
    id: UUID
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    position: int | None = None
    note: str | None = None


@command("surfacing.promotion.update", permission=CURATE, audiences=PLATFORM)
def promotion_update(ctx: Context, data: PromotionChange) -> dict[str, Any]:
    p = places.change_promotion(ctx, places.promotion(data.id),
                                {k: v for k, v in data.__dict__.items() if k != "id" and v is not None})
    return shapes.promotion(p, store().listings.get(p.listing_id))


@command("surfacing.promotion.remove", permission=CURATE, audiences=PLATFORM)
def promotion_remove(ctx: Context, data: ById) -> dict[str, Any]:
    store().promotions.delete(places.promotion(data.id).id)
    return {"removed": True}


# The platform's collections.

@query("surfacing.curated.list", permission=CURATE, audiences=PLATFORM)
def curated_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.collection(c) for c in places.collections(None)]}


@dataclass
class CollectionFields:
    title: str | None = None
    about: str | None = None
    listings: list[UUID] | None = None
    active: bool | None = None
    position: int | None = None


@command("surfacing.curated.create", permission=CURATE, audiences=PLATFORM)
def curated_create(ctx: Context, data: CollectionFields) -> dict[str, Any]:
    """A collection of listings from any places, such as "Back to school"."""
    c = places.make_collection(ctx, None, data.__dict__)
    return shapes.collection(c, store().listings.many(c.listings), live_only=False)


@dataclass
class CollectionChange(CollectionFields):
    id: UUID | None = None


@command("surfacing.curated.update", permission=CURATE, audiences=PLATFORM)
def curated_update(ctx: Context, data: CollectionChange) -> dict[str, Any]:
    if data.id is None:
        raise NotFound(code="collection_not_found")
    c = places.change_collection(ctx, places.collection(ctx, data.id, None), data.__dict__)
    return shapes.collection(c, store().listings.many(c.listings), live_only=False)


@command("surfacing.curated.remove", permission=CURATE, audiences=PLATFORM)
def curated_remove(ctx: Context, data: ById) -> dict[str, Any]:
    store().collections.delete(places.collection(ctx, data.id, None).id)
    return {"removed": True}


OPERATIONS = [listing_all, take_down, restore, promotion_list, promotion_create, promotion_update,
              promotion_remove, curated_list, curated_create, curated_update, curated_remove]
