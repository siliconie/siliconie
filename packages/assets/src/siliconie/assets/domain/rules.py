"""Assets' rules: names, how a kind moves, capacity and state."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

MAX_CAPACITY = Decimal("1000000000")
MAX_SEATS = 10_000


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def mode(kind: str, value: Any) -> str:
    """A built-in kind moves in one of its modes (the first when none is given); another kind in any word."""
    found = text(value, "mode", 30)
    allowed = e.MODES.get(kind)
    if allowed is None:
        return found
    if not found:
        return allowed[0]
    if found not in allowed:
        raise Rejected("mode", "invalid_asset_mode")
    return found


def capacity(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or not 0 <= found <= MAX_CAPACITY:
        raise Rejected(field, "invalid")
    return found.quantize(Decimal("0.001")).normalize()


def seats(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_SEATS:
        raise Rejected("seats", "invalid")
    return value


def status(value: Any) -> str:
    if value not in e.STATUSES:
        raise Rejected("status", "invalid_asset_status")
    return value
