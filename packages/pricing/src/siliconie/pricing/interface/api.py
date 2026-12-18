"""What other packages may use of pricing.

    from siliconie.pricing.interface import api as pricing

    pricing.add(place, "logistics.delivery", {"name": "Arusha", "area": {"regions": ["Arusha"]}, "base": "3000",
                                              "per_kg": "500", "eta_days": 1})
    pricing.quote(place, "logistics.delivery", {"region": "Arusha", "district": "Meru"}, weight_grams=2500)
    # {"rate": ..., "fee": Decimal("4500.00"), "currency": "TZS", "eta_days": 1, "lines": [...]} or None
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from ..application import cards
from ..domain.entities import ZERO
from . import shapes


def rate(rate_id: Any) -> dict[str, Any] | None:
    try:
        return shapes.rate(cards.get(rate_id))
    except Exception:
        return None


def add(place: UUID, service: str, given: dict[str, Any], *, rate_id: UUID | None = None) -> dict[str, Any]:
    """Add a rate. Raises Invalid naming a wrong field."""
    return shapes.rate(cards.add(place, service, given, rate_id=rate_id))


def change(rate_id: Any, given: dict[str, Any], place: UUID | None = None) -> dict[str, Any]:
    return shapes.rate(cards.change(rate_id, given, place))


def remove(rate_id: Any, place: UUID | None = None) -> None:
    cards.remove(rate_id, place)


def of_place(place: UUID, service: str = "") -> list[dict[str, Any]]:
    return [shapes.rate(r) for r in cards.of_place(place, service)]


def quote(place: UUID, service: str, to: dict[str, Any], *, weight_grams: int = 0, value: Decimal = ZERO,
          currency: str = "", distance_km: float | None = None, extras: Any = None) -> dict[str, Any] | None:
    """The closest-fitting, cheapest rate's price for the service to an address (``fee`` a Decimal), or None.
    ``extras`` names the optional surcharges wanted (such as ``["Fragile"]``); the answer lists the rate's
    ``extras`` and the ``chosen`` ones. Raises Invalid when the rate does not offer one asked for."""
    return cards.quote(place, service, to, weight_grams=weight_grams, value=value, currency=currency,
                       distance_km=distance_km, extras=extras)
