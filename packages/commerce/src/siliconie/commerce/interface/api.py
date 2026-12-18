"""Commerce for other packages, such as one that carries orders.

    from siliconie.commerce.interface import api as commerce

    commerce.shipment_moved(order_id, shipment_id, "delivered")  # picked_up, in_transit, delivered, failed
    commerce.order(order_id)                                     # an order, as its place sees it
"""
from __future__ import annotations

from typing import Any

from ..application import orders
from ..application.ports import Discounts, Shipping, store
from . import shapes

__all__ = ["Discounts", "Shipping", "order", "shipment_moved"]


def shipment_moved(order_id: Any, shipment_id: Any, status: str, note: str = "") -> bool:
    """Answers whether the order took the step."""
    return orders.shipment_moved(order_id, str(shipment_id), status, note)


def order(order_id: Any) -> dict[str, Any] | None:
    try:
        found = orders.find(order_id)
    except Exception:
        return None
    return shapes.order(found, store().lines.of(found.id), buyer=False)
