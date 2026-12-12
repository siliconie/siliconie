"""The spaces listings are shown in: the marketplace (the whole platform), a place's shop page, and a community
(its members only)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, plugin

from ..application.listings import is_staff
from ..application.ports import Space, entitled
from ..domain import entities as e


class _Open(Space):
    def can_publish(self, ctx: Context, listing: e.Listing, scope: str) -> bool:
        return is_staff(ctx, listing) and entitled(ctx)


@plugin("marketplace", default=True)
class Marketplace(_Open):
    code = e.MARKETPLACE


@plugin("storefront", default=True)
class Storefront(_Open):
    code = e.STOREFRONT


def _member(ctx: Context, scope: Any) -> bool:
    from siliconie.container.interface import api as containers

    if ctx.actor.system:
        return True
    if ctx.actor.anonymous:
        return False
    try:
        return containers.is_member(ctx.actor.id, UUID(str(scope)))
    except ValueError:
        return False


@plugin("community", default=True)
class Community(Space):
    code = e.COMMUNITY
    scoped = True

    def can_publish(self, ctx: Context, listing: e.Listing, scope: str) -> bool:
        return is_staff(ctx, listing) and entitled(ctx) and _member(ctx, scope)

    def can_see(self, ctx: Context, scope: str) -> bool:
        return _member(ctx, scope)


PLUGINS = [Marketplace, Storefront, Community]
