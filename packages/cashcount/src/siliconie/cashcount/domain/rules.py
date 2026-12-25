"""Cash count rules: checking values and counted notes."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def money(value: Any, name: str = "amount") -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("10000000000"):
        raise Rejected(name, "out_of_range")
    return out


def denominations(value: Any) -> dict[str, int]:
    """Notes and coins counted: a value (such as "10000") and how many. Values are positive money."""
    if value in (None, {}):
        return {}
    if not isinstance(value, dict) or len(value) > 30:
        raise Rejected("denominations", "invalid_denominations")
    out = {}
    for k, n in value.items():
        try:
            face, count = Decimal(str(k)), int(n)
        except (InvalidOperation, ValueError, TypeError):
            raise Rejected("denominations", "invalid_denominations") from None
        if face <= 0 or count < 0 or count > 1_000_000:
            raise Rejected("denominations", "invalid_denominations")
        if count:
            out[str(face.normalize()) if face != face.to_integral() else str(int(face))] = count
    return out


def counted(notes: dict[str, int]) -> Decimal:
    return sum((Decimal(k) * n for k, n in notes.items()), Decimal("0")).quantize(Decimal("0.01"))


def number(n: int, year: int) -> str:
    return f"CS-{year}-{n:04d}"
