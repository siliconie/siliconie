"""Leave's rules, apart from any storage."""
from __future__ import annotations

from collections.abc import Collection
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

HALF = Decimal("0.5")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def days(value: Any, field: str, *, below: bool = False) -> Decimal:
    """Days in halves: 0, 0.5, 1, 1.5, ... up to 366 (and as far below zero, where ``below``)."""
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "invalid_leave_days") from None
    if not found.is_finite() or (found * 2) % 1 or abs(found) > 366 or found < 0 and not below:
        raise Rejected(field, "invalid_leave_days")
    return found.quantize(Decimal("0.1"))


def day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(field, "invalid_date") from None


def working_days(value: Any) -> list[int]:
    """The days of the week people work, 0 Monday to 6 Sunday."""
    if not isinstance(value, list) or not value or any(not isinstance(d, int) or isinstance(d, bool)
                                                       or not 0 <= d <= 6 for d in value):
        raise Rejected("value", "invalid_working_days")
    return sorted(set(value))


def count(start: date, end: date, *, start_half: bool, end_half: bool, working: Collection[int],
          holidays: Collection[date]) -> Decimal:
    """Working days from ``start`` to ``end``, both counted, leaving out holidays; a half day off at either end."""
    if end < start:
        raise Rejected("end_on", "ends_before_it_starts")
    if (end - start).days > 366:
        raise Rejected("end_on", "too_long")
    total, at = Decimal(0), start
    while at <= end:
        if at.weekday() in working and at not in holidays:
            total += HALF if (at == start and start_half) or (at == end and end_half) else 1
        at += timedelta(days=1)
    if start == end and start_half and end_half:
        raise Rejected("end_half", "half_twice")
    return total.quantize(Decimal("0.1"))


def available(b: e.Balance, taken: Decimal, waiting: Decimal) -> Decimal:
    return b.allowance + b.carried + b.adjustment - taken - waiting


def carry(kind: e.Kind, left: Decimal) -> Decimal:
    return max(Decimal(0), min(left, kind.carry_most))
