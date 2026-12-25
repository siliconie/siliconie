"""Trade rules: checking text, quantities and money, and small maps of details."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

CENT = Decimal("0.01")


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def day(value: Any, name: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return value if isinstance(value, date) else date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


def number(value: Any, name: str, places: str) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal(places))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("100000000000"):
        raise Rejected(name, "out_of_range")
    return out


def details(value: Any, name: str) -> dict[str, str]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict) or len(value) > 30:
        raise Rejected(name, "invalid")
    return {text(k, name, 60, needed=True): text(v, name, 300) for k, v in value.items()}


def share(amount: Decimal, percent: int) -> Decimal:
    return (amount * Decimal(percent) / 100).quantize(CENT, rounding=ROUND_HALF_UP)
