"""Surfacing's plug-ins for engagement: a listing is liked, saved, shared, rated and reported; a place's shop page is
followed, rated and reported. What people do with a listing weighs in its score."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin

from siliconie.engagement.interface.targets import (BOOKMARK, FOLLOW, RATE, REACT, REPORT, SHARE, RatingRules,
                                                     ReactionRules, Rules, TargetType)

from ..application import listings
from ..application.ports import store
from ..domain import entities as e

LISTING_RULES = Rules(actions=frozenset({REACT, RATE, BOOKMARK, SHARE, REPORT}), reactions=ReactionRules(),
                      ratings=RatingRules())
SHOP_RULES = Rules(actions=frozenset({FOLLOW, RATE, SHARE, REPORT}), ratings=RatingRules())


def _listing(target_id: str) -> e.Listing | None:
    try:
        return store().listings.get(UUID(str(target_id)))
    except ValueError:
        return None


@plugin("surfacing_listing", default=True)
class Listings(TargetType):
    type = e.LISTING

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        found = _listing(target_id)
        return found.container_id if found else None

    def can_see(self, ctx: Any, target_id: str) -> bool:
        found = _listing(target_id)
        return found is not None and listings.visible(ctx, found)

    def rules(self, ctx: Any, target_id: str) -> Rules:
        return LISTING_RULES

    def can_moderate(self, ctx: Any, target_id: str) -> bool:
        found = _listing(target_id)
        return found is not None and listings.is_staff(ctx, found)

    def about(self, ctx: Any, target_id: str) -> dict[str, Any]:
        found = _listing(target_id)
        return {} if found is None else {"title": found.title, "link": f"/listings/{found.id}", "owner": None}


def _shop(target_id: str) -> UUID | None:
    from siliconie.container.interface import api as containers

    try:
        place = UUID(str(target_id))
    except ValueError:
        return None
    there = containers.container_of(place)
    shop = store().storefronts.get(place)
    return place if there is not None and there.active and (shop is None or shop.active) else None


@plugin("surfacing_storefront", default=True)
class Shops(TargetType):
    type = e.SHOP

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        return _shop(target_id)

    def can_see(self, ctx: Any, target_id: str) -> bool:
        return _shop(target_id) is not None

    def rules(self, ctx: Any, target_id: str) -> Rules:
        return SHOP_RULES

    def can_moderate(self, ctx: Any, target_id: str) -> bool:
        import dataclasses

        from siliconie.kernel import allowed, registry

        place = _shop(target_id)
        there = registry.one("kernel.container_directory").resolve(place) if place else None
        return there is not None and allowed(dataclasses.replace(ctx, container=there), listings.LIST)

    def about(self, ctx: Any, target_id: str) -> dict[str, Any]:
        from ..application.places import storefront

        place = _shop(target_id)
        return {} if place is None else {"title": storefront(place).name, "link": f"/shops/{place}", "owner": None}


def _rescore(event: Any) -> None:
    if event.target_type == e.LISTING:
        listings.rescore(event.target_id)


@on("engagement.reaction.added")
def reacted(ctx: Context, event: Any) -> None:
    _rescore(event)


@on("engagement.reaction.removed")
def unreacted(ctx: Context, event: Any) -> None:
    _rescore(event)


@on("engagement.rating.set")
def rated(ctx: Context, event: Any) -> None:
    _rescore(event)


@on("engagement.rating.removed")
def unrated(ctx: Context, event: Any) -> None:
    _rescore(event)


@on("engagement.bookmark.added")
def saved(ctx: Context, event: Any) -> None:
    _rescore(event)


@on("engagement.bookmark.removed")
def unsaved(ctx: Context, event: Any) -> None:
    _rescore(event)


@on("engagement.shared")
def shared(ctx: Context, event: Any) -> None:
    _rescore(event)


PLUGINS = [Listings, Shops]
LISTENERS = [reacted, unreacted, rated, unrated, saved, unsaved, shared]
