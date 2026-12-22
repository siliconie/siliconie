"""Goals' rules: what a value may be, and how progress is worked out."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import DONE_OR_NOT, Measure
from .errors import Rejected

HUNDRED = Decimal(100)


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def number(value: Any, field: str, *, low: Decimal | None = None, high: Decimal | None = None) -> Decimal:
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_measure_number") from None
    if not found.is_finite() or abs(found) >= Decimal("1e12") or (low is not None and found < low) or (
            high is not None and found > high):
        raise Rejected(field, "out_of_range")
    return found.quantize(Decimal("0.01"))


def measured(m: Measure) -> Decimal:
    """How far a measure is, 0 to 100: done or not; or from its start toward its target, either way."""
    if m.kind == DONE_OR_NOT:
        return HUNDRED if m.current >= 1 else Decimal(0)
    if m.target == m.start:
        return HUNDRED if m.current == m.target else Decimal(0)
    share = (m.current - m.start) / (m.target - m.start) * HUNDRED
    return clamp(share)


def clamp(value: Decimal) -> Decimal:
    return min(HUNDRED, max(Decimal(0), value)).quantize(Decimal("0.1"))


def weighted(parts: list[tuple[Decimal, Decimal]]) -> Decimal:
    """The average of (progress, weight) pairs, by weight."""
    total = sum((w for _, w in parts), Decimal(0))
    if total <= 0:
        return Decimal(0)
    return clamp(sum((p * w for p, w in parts), Decimal(0)) / total)
