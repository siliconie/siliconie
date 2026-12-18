"""Analytics behind surfacing's feeds, where surfacing is installed: ``for_you`` from what the person did, if they
allow personalisation, and ``similar`` from what people took together."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import plugin

from siliconie.surfacing.interface import api as surfacing

from ..application import recommending


@plugin("analytics", default=True)
class Recommender(surfacing.Recommender):
    def for_person(self, ctx: Any, limit: int) -> list[str]:
        person = None if (ctx.actor.anonymous or ctx.actor.system) else ctx.actor.id
        found, how = recommending.for_person(person, limit=limit)
        return [k for k, _ in found] if how == "personal" else []

    def similar(self, listing_id: str, limit: int) -> list[str]:
        return [k for k, _ in recommending.similar(listing_id, limit=limit)]


PLUGINS = [Recommender]
