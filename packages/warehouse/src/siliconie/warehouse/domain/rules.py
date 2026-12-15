"""Warehouse rules: codes, quantities, and where goods in bond may stand."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def code(value: Any, field: str = "code") -> str:
    return text(value, field, 30, required=True).upper()


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_location_kind")
    return value


def quantity(value: Any, field: str = "quantity", *, zero: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value if value not in (None, "") else "x"))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or found < 0 or (found == 0 and not zero) or found >= Decimal("1000000000000"):
        raise Rejected(field, "invalid")
    return found.quantize(Decimal("0.001"))


def money(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or found < 0 or found >= Decimal("100000000000000"):
        raise Rejected(field, "invalid")
    return found.quantize(Decimal("0.01"))


def check_place(lot: e.Lot, location: e.Location) -> None:
    """Goods in bond stand only in a bonded location."""
    if lot.held and location.kind != "bonded":
        raise Rejected("location", "bonded_location_required")
