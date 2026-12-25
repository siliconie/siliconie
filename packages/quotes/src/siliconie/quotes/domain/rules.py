"""Quote rules: checking text and lines, and adding them up."""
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
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


def lines(value: Any, most: int) -> list[dict]:
    if not isinstance(value, list) or not value or len(value) > most:
        raise Rejected("lines", "invalid_quote_lines")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("lines", "invalid_quote_lines")
        try:
            qty = Decimal(str(x.get("quantity", 1))).quantize(Decimal("0.001"))
            price = Decimal(str(x.get("unit_price"))).quantize(CENT)
        except (InvalidOperation, ValueError):
            raise Rejected("lines", "invalid_quote_lines") from None
        if qty <= 0 or price < 0 or qty * price > Decimal("100000000000"):
            raise Rejected("lines", "invalid_quote_lines")
        out.append({"description": text(x.get("description"), "lines", 300, needed=True), "quantity": str(qty),
                    "unit": text(x.get("unit"), "lines", 20), "unit_price": str(price),
                    "total": str((qty * price).quantize(CENT, rounding=ROUND_HALF_UP))})
    return out


def total(lines_: list[dict]) -> Decimal:
    return sum((Decimal(x["total"]) for x in lines_), Decimal("0.00"))


def share(amount: Decimal, percent: int) -> Decimal:
    return (amount * Decimal(percent) / 100).quantize(CENT, rounding=ROUND_HALF_UP)
