"""Subscription plans as offers, where subscriptions is installed: buying a plan pays its first period. Once the
order is paid, what was paid becomes the buyer's credit with the place and they are subscribed, as if they had
paid the plan themselves; if they cannot be (they subscribed meanwhile, the plan was archived), the money stays
their credit. One of a plan at a time; a plan is not sent back, though its money may be refunded."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, plugin

from siliconie.subscriptions.interface import api as subscriptions

from ..application.ports import Offer

TYPE = "subscriptions.plan"


@plugin("subscriptions_plan", default=True)
class Plans(Offer):
    type = TYPE
    returnable = False

    def describe(self, offer_id: UUID) -> dict[str, Any] | None:
        plan = subscriptions.plan(offer_id)
        if plan is None:
            return None
        every = f"{plan['every']} {plan['interval']}s" if plan["every"] > 1 else plan["interval"]
        return {"id": plan["id"], "place": plan["place"], "item": plan["id"], "title": plan["name"],
                "price": Decimal(plan["price"]), "currency": plan["currency"], "kind": "subscription",
                "options": {"every": every},
                "for_sale": (plan["status"] == "active" and plan["visibility"] == "public"
                             and Decimal(plan["price"]) > 0),
                "available": None, "weight_grams": Decimal(0), "max_quantity": Decimal(1)}

    def refuse(self, person: UUID, found: dict[str, Any]) -> str:
        return "already_subscribed" if subscriptions.subscribed(person, found["id"]) else ""

    def hand_over(self, there, offer_id, buyer, quantity, reference, paid, currency) -> dict[str, Any]:
        found = subscriptions.buy(there, buyer, offer_id, paid, currency, reference)
        if found is None:
            raise Conflict(code="kept_as_credit")
        return {"subscription": str(found)}
PLUGINS = [Plans]
