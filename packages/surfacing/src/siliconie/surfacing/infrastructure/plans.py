"""Subscription plans as things to list, where subscriptions is installed: a place's public plans, bought through
commerce. A plan is listed when its place's staff list it (or the place lists things on its own); changing,
archiving or hiding it keeps the listing fresh."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, on, plugin
from siliconie.kernel.isolation import system_context

from siliconie.subscriptions.interface import api as subscriptions

from ..application import listings
from ..application.ports import SourceType
from ..domain import entities as e

TYPE = "subscriptions.plan"
MANAGE = "subscriptions.manage"


@plugin("subscriptions_plan", default=True)
class Plans(SourceType):
    type = TYPE

    def snapshot(self, source_id: str) -> e.Snapshot | None:
        try:
            found = subscriptions.plan(UUID(str(source_id)))
        except ValueError:
            return None
        if found is None:
            return None
        every = f"{found['every']} {found['interval']}s" if found["every"] > 1 else found["interval"]
        price = Decimal(found["price"])
        return e.Snapshot(
            place=found["place"], title=found["name"], kind="subscription",
            summary=str(found.get("description") or "")[:2000], currency=found["currency"], price=price,
            tags=[x for x in [found.get("kind") or "", *(found.get("labels") or [])] if x],
            attributes={"every": every, "trial_days": found.get("trial_days") or 0,
                        "features": list(found.get("features") or [])[:20]},
            available=None,
            listable=found["status"] == "active" and found["visibility"] == "public" and price > 0,
            link=f"/plans/{found['id']}",
            action={"via": "commerce", "offer_type": TYPE, "offer": str(found["id"])})

    def can_list(self, ctx: Context, source_id: str) -> bool:
        return allowed(ctx, MANAGE)


@on("subscriptions.plan.changed")
def changed(ctx: Context, event: Any) -> None:
    snap = Plans().snapshot(str(event.plan))
    if snap is not None and snap.listable:
        with system_context(event.container) as there:
            listings.auto_list(there, TYPE, str(event.plan))
    else:
        listings.refresh(TYPE, str(event.plan))


PLUGINS = [Plans]
LISTENERS = [changed]
