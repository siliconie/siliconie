"""Inventory variants as offers: goods, digital goods and services a place keeps in its inventory. Stock is held
while the buyer pays and sold once paid; digital goods are handed over from inventory; returns go back on the
shelf."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from siliconie.inventory.interface import api as inventory

from ..application.ports import Offer
from ..domain import entities as e


def _lines(lines: list[dict[str, Any]]) -> list[dict[str, str]]:
    return [{"variant": x["offer"], "quantity": str(x["quantity"])} for x in lines]


def _slots(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [x for x in lines if x.get("slot")]


@plugin("inventory_variant", default=True)
class Variants(Offer):
    type = e.VARIANT

    def offers_of(self, item_id: UUID) -> list[UUID]:
        item = inventory.describe(item_id) or {}
        return [UUID(str(v["id"])) for v in item.get("variants") or [] if v.get("active", True)]

    def describe(self, offer_id: UUID) -> dict[str, Any] | None:
        found = inventory.variant(offer_id)
        if found is None:
            return None
        item = inventory.describe(found["item"]) or {}
        return {"id": found["id"], "place": found["place"], "item": found["item"], "title": found["title"],
                "price": Decimal(found["price"]), "currency": found["currency"], "kind": found["kind"],
                "options": dict(found.get("options") or {}),
                "for_sale": bool(found["active"]) and found["status"] == "active",
                "available": None if found["available"] is None else Decimal(found["available"]),
                "weight_grams": Decimal(str((item.get("details") or {}).get("weight_grams") or 0)),
                "max_quantity": None, "bookable": bool(found.get("bookable")),
                "categories": list(item.get("categories") or []),
                "picture": found.get("picture") or found.get("cover")}

    def reserve(self, there, lines, reference, minutes) -> None:
        inventory.reserve(there, _lines(lines), reference, minutes=minutes)
        for x in _slots(lines):  # a slot is held as long as the order waits for its payment
            inventory.book(there, x["offer"], x["slot"], x["quantity"], reference, None, minutes=minutes)

    def extend(self, there, reference, until) -> None:
        inventory.extend(there, reference, until)

    def commit(self, there, reference, lines) -> None:
        inventory.commit(there, reference, _lines(lines))
        inventory.confirm_bookings(there, reference)

    def release(self, there, reference) -> None:
        inventory.release(there, reference)
        inventory.release_bookings(there, reference)

    def void(self, there, reference) -> None:
        inventory.void(there, reference)
        inventory.release_bookings(there, reference)

    def hand_over(self, there, offer_id, buyer, quantity, reference, paid, currency) -> dict[str, Any]:
        return {"grants": len(inventory.deliver(there, offer_id, buyer, reference))}

    def take_back(self, there, offer_id, quantity, line_reference, reference, note) -> None:
        found = inventory.variant(offer_id) or {}
        if found.get("kind") == "digital":
            inventory.revoke(there, line_reference)
        else:
            inventory.put_back(there, offer_id, str(quantity), reference, note=note)
