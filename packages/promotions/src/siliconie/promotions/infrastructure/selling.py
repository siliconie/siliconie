"""Promotions in commerce's checkouts, where commerce is installed: carts and orders are priced with the place's
sales, bundles and the code the buyer gives; each order holds its uses until it is called off."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, plugin

from siliconie.commerce.interface import api as commerce

from ..application import pricing


@plugin("promotions", default=True)
class Promotions(commerce.Discounts):
    def price(self, place: UUID, buyer: UUID | None, currency: str, lines: list[dict[str, Any]],
              code: str = "") -> dict[str, Any]:
        found = pricing.price(place, buyer, currency, lines, code)
        keys = [str(x["key"]) for x in lines]
        return {"lines": {k: {"unit_price": found.unit_price.get(k), "label": found.sale_label.get(k, ""),
                              "discount": found.discount.get(k), "deals": found.deals.get(k, [])}
                          for k in keys},
                "discount": found.total_discount(), "note": "; ".join(found.notes),
                "free_delivery": found.free_delivery, "applied": {str(k): v for k, v in found.applied.items()}}

    def redeem(self, there: Context, reference: str, buyer: UUID | None, applied: dict[str, Any]) -> None:
        pricing.redeem(there, reference, buyer, applied)

    def release(self, there: Context, reference: str) -> None:
        pricing.release(reference)


PLUGINS = [Promotions]
