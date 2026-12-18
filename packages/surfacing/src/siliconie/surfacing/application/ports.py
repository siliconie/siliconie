"""Surfacing's ports: its store; the source types other packages plug in (what can be listed) and the spaces
(where listings are shown); and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotEntitled, contract, registry, types

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from ..domain.repositories import Collections, Listings, Promotions, Publications, Storefronts


@contract
class Store(Contract):
    name = "surfacing.store"
    mode = Mode.ONE

    listings: Listings
    publications: Publications
    storefronts: Storefronts
    collections: Collections
    promotions: Promotions


@contract
class SourceType(Contract):
    """A kind of thing that can be listed, plugged in by the package that owns it, such as ``inventory.item``.
    Surfacing never reads another package's records: it asks the source type, and keeps what it says as the
    listing's snapshot. The package calls ``surfacing.api.refresh`` when the thing changes.

    ``ctx`` is the asking person's, in the thing's place."""

    name = "surfacing.source"
    mode = Mode.ALL
    type: str = ""

    def snapshot(self, source_id: str) -> e.Snapshot | None:
        """What the thing is now, or None when there is no such thing."""
        raise NotImplementedError

    def can_list(self, ctx: Context, source_id: str) -> bool:
        """May the person in ``ctx`` list the thing (such as its place's staff)?"""
        raise NotImplementedError


@contract
class Space(Contract):
    """Somewhere listings are shown. Built in: the marketplace, a place's shop page and a community."""

    name = "surfacing.space"
    mode = Mode.ALL
    code: str = ""
    scoped: bool = False  # a scope (such as a community's id) says which one

    def can_publish(self, ctx: Context, listing: e.Listing, scope: str) -> bool:
        """May the person in ``ctx`` (in the listing's place) show the listing here?"""
        raise NotImplementedError

    def can_see(self, ctx: Context, scope: str) -> bool:
        """May the person in ``ctx`` look in here? Anyone may look in the marketplace and shop pages."""
        return True


@contract
class Recommender(Contract):
    """Where feeds learn what people do, such as the analytics package. With none installed, ``for_you`` follows
    what the person saved and ``similar`` follows the listing's category. Each answers listing ids, best first,
    or an empty list when it has nothing to say."""

    name = "surfacing.recommender"
    mode = Mode.FIRST

    def for_person(self, ctx: Context, limit: int) -> list[str]:
        raise NotImplementedError

    def similar(self, listing_id: str, limit: int) -> list[str]:
        raise NotImplementedError


def recommenders() -> list[Recommender]:
    return list(registry.active("surfacing.recommender"))


def store() -> Store:
    return registry.one("surfacing.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def source(source_type: str) -> SourceType:
    found = types.serving("surfacing.source", source_type)
    if found is None:
        raise Invalid(fields={"source_type": "unknown_source"})
    return found


def space(code: str) -> Space:
    for found in registry.active("surfacing.space"):
        if found.code == code:
            return found
    raise Invalid(fields={"space": "unknown_space"})


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def entitled(there: Context, operation: str = "surfacing") -> bool:
    """Whether the place may list things, as its licence says. Looking needs no licence."""
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


def require_entitled(there: Context, operation: str = "surfacing") -> None:
    if not entitled(there, operation):
        raise NotEntitled()


def weights(ctx: Context) -> e.Weights:
    w = e.Weights()
    for name in ("text", "fresh", "engagement", "views", "available", "promoted", "fresh_days"):
        found = ctx.settings(f"surfacing.weight_{name}" if name != "fresh_days" else "surfacing.fresh_days")
        if found is not None:
            setattr(w, name, float(found))
    return w


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
