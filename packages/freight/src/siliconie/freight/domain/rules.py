"""Freight's rules: cargo, money, and the order a booking moves in."""
from __future__ import annotations

import secrets
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def amount(value: Any, field: str, *, places: str = "0.01") -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or found < 0 or found >= Decimal("100000000000000"):
        raise Rejected(field, "invalid")
    return found.quantize(Decimal(places))


def cargo(kg: Any, m3: Any, pieces: Any) -> tuple[Decimal, Decimal, int]:
    """Something to carry: weight, volume or pieces, at least one above zero."""
    weight, volume = amount(kg, "kg", places="0.001"), amount(m3, "m3", places="0.001")
    if isinstance(pieces, bool) or not isinstance(pieces, int) or not 0 <= pieces <= 1000000:
        raise Rejected("pieces", "invalid_cargo")
    if not (weight or volume or pieces):
        raise Rejected("kg", "invalid_cargo")
    return weight, volume, pieces


def mode(service: str) -> str | None:
    """``freight.sea`` and ``freight.air`` (and anything under them) carry freight."""
    parts = service.split(".")
    return parts[1] if len(parts) >= 2 and parts[0] == "freight" and parts[1] in ("sea", "air") else None


def bill_number(mode_: str) -> str:
    """A bill of lading (BL...) for sea, an air waybill (AWB...) for air."""
    return ("BL" if mode_ == "sea" else "AWB") + "".join(secrets.choice(_ALPHABET) for _ in range(9))


def can_move(booking: e.Booking, status: str) -> bool:
    return e.MOVES.get(booking.status) == status
