"""Delivery for commerce's orders, where commerce is installed: quotes come from the shop's carrier's zones, a paid
order's goods become a shipment (the buyer's pickup code is the code they give at the door), and each step it takes
is reported back to the order."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, on, plugin

from siliconie.commerce.interface import api as commerce

from ..application import carriers, shipments

ORDER = "commerce.order"


@plugin("logistics", default=True)
class Delivery(commerce.Shipping):
    def quote(self, place: UUID, address: dict[str, Any], weight_grams: int, value: Decimal,
              currency: str) -> dict[str, Any] | None:
        return carriers.quote(place, address, weight_grams, value, currency)

    def ship(self, there: Context, order: dict[str, Any]) -> dict[str, Any]:
        made = shipments.send(there, {
            "reference": order["number"], "destination": order["address"], "recipient": order["buyer"],
            "recipient_name": order.get("buyer_name") or "", "recipient_phone": order["phone"],
            "items": order["lines"], "weight_grams": int(order.get("weight_grams") or 0),
            "value": str(order["value"]), "currency": order["currency"], "fee": str(order["fee"]),
            "delivery_code": order.get("pickup_code") or ""}, source_type=ORDER, source_id=str(order["id"]))
        return {"shipment": str(made.id), "tracking_code": made.tracking_code}

    def cancel(self, there: Context, shipment_id: str) -> bool:
        try:
            found = shipments.find(shipment_id)
            if found.status == "cancelled":
                return True
            shipments.cancel(there, found, "The order was cancelled.")
        except (Conflict, NotFound):
            return False
        return True


@on("logistics.shipment.moved")
def moved(ctx: Context, event: Any) -> None:
    if event.source_type == ORDER and event.source_id:
        commerce.shipment_moved(event.source_id, event.shipment, event.status, event.note)


PLUGINS = [Delivery]
LISTENERS = [moved]
