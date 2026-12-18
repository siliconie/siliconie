"""What surfacing keeps: listings (a picture of something another package owns, kept fresh), where they are
published, places' shop pages, hand-made collections and featured slots."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

DRAFT, ACTIVE, ARCHIVED, REMOVED = "draft", "active", "archived", "removed"
STATUSES = (DRAFT, ACTIVE, ARCHIVED, REMOVED)

MARKETPLACE, STOREFRONT, COMMUNITY = "marketplace", "storefront", "community"

LISTING = "surfacing.listing"  # the engagement target type of a listing
SHOP = "surfacing.storefront"  # the engagement target type of a place's shop page, which people follow and rate


@dataclass
class Snapshot:
    """What a source says about one of its things, for showing and finding it."""

    place: UUID
    title: str
    kind: str = ""
    summary: str = ""
    pictures: list[str] = field(default_factory=list)
    currency: str = ""
    price: Decimal | None = None
    price_to: Decimal | None = None
    category: list[str] = field(default_factory=list)  # the path of names, top first
    tags: list[str] = field(default_factory=list)
    brand: str = ""
    unit: str = ""
    barcode: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)
    available: bool | None = None  # None: the source does not count
    listable: bool = True  # False: it may not be shown now (such as an archived item)
    link: str = ""  # where an app opens it
    action: dict[str, Any] = field(default_factory=dict)  # how it is bought or used, such as {"via": "commerce"}
    # pictures and videos: [{"file", "kind": "image"|"video", "caption", "alt", "match": {"colour": "Red"}}]
    media: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Listing:
    id: UUID
    container_id: UUID
    source_type: str
    source_id: str
    status: str = DRAFT
    title: str = ""
    kind: str = ""
    summary: str = ""
    pictures: list[str] = field(default_factory=list)
    currency: str = ""
    price: Decimal | None = None
    price_to: Decimal | None = None
    category: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    brand: str = ""
    unit: str = ""
    barcode: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)
    available: bool | None = None
    link: str = ""
    action: dict[str, Any] = field(default_factory=dict)
    group_key: str = ""  # listings with the same key are the same product, sold by several places
    media: list[dict[str, Any]] = field(default_factory=list)  # the source's own
    branding: list[dict[str, Any]] = field(default_factory=list)  # the place's, for this listing only
    city: str = ""
    latitude: float | None = None
    longitude: float | None = None
    engagement: float = 0.0  # from likes, saves, follows and ratings
    rating: Decimal | None = None
    ratings: int = 0
    views: int = 0
    reason: str = ""  # why a curator took it down
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    published_at: datetime | None = None


@dataclass
class Publication:
    """A listing shown in a space: the marketplace, its place's shop page, or a community (``scope``)."""

    id: UUID
    listing_id: UUID
    container_id: UUID  # the listing's place
    space: str
    scope: str = ""  # the community's id, for a community; "" otherwise
    by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Storefront:
    """A place's shop page."""

    container_id: UUID
    name: str = ""
    about: str = ""
    picture: str = ""
    city: str = ""
    latitude: float | None = None
    longitude: float | None = None
    active: bool = True
    updated_at: datetime | None = None
    media: list[dict[str, Any]] = field(default_factory=list)  # banners, a logo, videos: the shop's branding


@dataclass
class Collection:
    """Listings put together by hand: a place's (``container_id``) or the platform's (None)."""

    id: UUID
    container_id: UUID | None
    title: str
    about: str = ""
    listings: list[UUID] = field(default_factory=list)
    active: bool = True
    position: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Promotion:
    """A featured slot: a listing shown first in a space for a while."""

    id: UUID
    listing_id: UUID
    space: str
    scope: str = ""
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    position: int = 0
    note: str = ""
    by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Query:
    """What a search asks for."""

    space: str = MARKETPLACE
    scope: str = ""
    text: str = ""
    kinds: list[str] = field(default_factory=list)
    category: str = ""  # a category key such as "food/grains", with what is under it
    places: list[UUID] = field(default_factory=list)
    currency: str = ""
    price_from: Decimal | None = None
    price_to: Decimal | None = None
    available: bool = False  # only what can be had now
    attributes: dict[str, Any] = field(default_factory=dict)
    near: tuple[float, float] | None = None
    within_km: float = 0.0
    listings: list[UUID] | None = None  # only these (for feeds)
    exclude: list[UUID] = field(default_factory=list)
    limit: int = 500
    newest: bool = False  # order candidates by when they were published rather than by match


@dataclass
class Weights:
    """How much each thing counts in a listing's score, from the platform's settings."""

    text: float = 50
    fresh: float = 15
    engagement: float = 15
    views: float = 5
    available: float = 10
    promoted: float = 30
    fresh_days: float = 14  # after this many days, freshness counts half
