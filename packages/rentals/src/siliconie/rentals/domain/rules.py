"""Rentals' rules: checking values, and the months a lease bills."""
from __future__ import annotations

import calendar
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

_PERIOD = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def number(value: Any, name: str, low: int, high: int) -> int:
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected(name, "invalid") from None
    if out < low or out > high:
        raise Rejected(name, "out_of_range")
    return out


def money(value: Any, name: str) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("1000000000"):
        raise Rejected(name, "out_of_range")
    return out


def day(value: Any, name: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


def period(value: Any) -> str:
    out = str(value or "").strip()
    if not _PERIOD.match(out):
        raise Rejected("period", "invalid_rent_month")
    return out


def period_of(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def start_of(p: str) -> date:
    y, m = int(p[:4]), int(p[5:])
    return date(y, m, 1)


def end_of(p: str) -> date:
    y, m = int(p[:4]), int(p[5:])
    return date(y, m, calendar.monthrange(y, m)[1])


def next_period(p: str) -> str:
    y, m = int(p[:4]), int(p[5:])
    return f"{y + (m == 12):04d}-{1 if m == 12 else m + 1:02d}"


def due_on(p: str, due_day: int) -> date:
    """The day rent is due in a month: 1 to 28, so it exists in every month."""
    y, m = int(p[:4]), int(p[5:])
    return date(y, m, max(1, min(28, due_day)))


def covers(starts: date, ends: date | None, p: str) -> bool:
    """Whether a lease is in force on any day of the month."""
    return starts <= end_of(p) and (ends is None or ends >= start_of(p))
