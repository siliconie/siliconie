"""Logistics for other packages.

    from siliconie.logistics.interface import api as logistics

    logistics.quote(place, {"region": "Arusha"}, weight_grams=500, value=Decimal("20000"), currency="TZS")
    logistics.send(there, {...}, source_type="mypackage.thing", source_id="...")  # a shipment, as the shop
    logistics.shipment(shipment_id)
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import carriers, shipments
from ..application.ports import store
from . import shapes

__all__ = ["quote", "send", "shipment"]


def quote(place: UUID, address: dict[str, Any], weight_grams: int = 0, value: Decimal = Decimal(0),
          currency: str = "") -> dict[str, Any] | None:
    return carriers.quote(place, address, weight_grams, value, currency)


def send(there: Context, given: dict[str, Any], source_type: str = "", source_id: str = "") -> dict[str, Any]:
    """Moves are told as ``logistics.shipment.moved`` events carrying ``source_type`` and ``source_id``."""
    s = shipments.send(there, given, source_type=source_type, source_id=source_id)
    return {**shapes.shipment(s), "delivery_code": s.delivery_code}


def shipment(shipment_id: Any) -> dict[str, Any] | None:
    try:
        s = shipments.find(shipment_id)
    except Exception:
        return None
    return shapes.shipment(s, store().steps.of(s.id))
