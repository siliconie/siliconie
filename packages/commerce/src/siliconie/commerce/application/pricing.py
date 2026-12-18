"""What a place's lines cost once promotions are taken off, through the ``Discounts`` plug-in when there is one."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from ..domain import entities as e
from .ports import discounts

NONE: dict[str, Any] = {"lines": {}, "discount": e.ZERO, "note": "", "free_delivery": False, "applied": {}}


def priced(place: UUID, buyer: UUID | None, currency: str, lines: list[dict[str, Any]],
           code: str = "") -> dict[str, Any]:
    """``lines``: ``[{"key", "offer_type", "offer", "item", "categories", "quantity", "unit_price"}]``."""
    found = discounts()
    if found is None or not lines:
        if code:
            from siliconie.kernel import Conflict

            raise Conflict(code="no_codes_here")
        return {**NONE, "lines": {}}
    out = found.price(place, buyer, currency, lines, (code or "").strip())
    out["discount"] = Decimal(str(out.get("discount") or 0))
    return out


def line_of(key: Any, offer_type: str, offer_id: Any, info: dict[str, Any], quantity: Decimal,
            unit_price: Decimal) -> dict[str, Any]:
    return {"key": str(key), "offer_type": offer_type, "offer": str(offer_id), "item": str(info.get("item") or ""),
            "categories": list(info.get("categories") or []), "quantity": quantity, "unit_price": unit_price}


def redeem(there: Any, reference: str, buyer: UUID | None, found: dict[str, Any]) -> None:
    d = discounts()
    if d is not None and found.get("applied"):
        d.redeem(there, reference, buyer, found["applied"])


def release(there: Any, reference: str) -> None:
    d = discounts()
    if d is not None:
        d.release(there, reference)
