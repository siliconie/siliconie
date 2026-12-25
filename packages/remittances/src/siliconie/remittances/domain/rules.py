"""Remittance rules: checking values, months, and working out what is due."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def money(value: Any, name: str) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("10000000000"):
        raise Rejected(name, "out_of_range")
    return out


def percent(value: Any) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected("percent", "invalid") from None
    if out <= 0 or out > 100:
        raise Rejected("percent", "invalid_remittance_percent")
    return out


def month(value: Any) -> date:
    """A month as 2026-11 or any day in it; its first day."""
    raw = str(value or "")
    try:
        found = date.fromisoformat(raw + "-01" if len(raw) == 7 else raw)
    except ValueError:
        raise Rejected("month", "invalid_remittance_month") from None
    return found.replace(day=1)


def month_end(first: date) -> date:
    return first.replace(day=calendar.monthrange(first.year, first.month)[1])


def due_on(first: date, days: int) -> date:
    return month_end(first) + timedelta(days=days)


def share(amount: Decimal, pct: Decimal) -> Decimal:
    return (amount * pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
