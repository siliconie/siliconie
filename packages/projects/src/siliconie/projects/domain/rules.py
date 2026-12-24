"""Rules about projects, free of storage."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise Rejected(field, "invalid") from None


def money(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise Rejected(field, "invalid") from None
    if not Decimal("0") <= out < Decimal("100000000000000"):
        raise Rejected(field, "out_of_range")
    return out


def currency(value: Any) -> str:
    out = str(value or "").strip().upper()
    if len(out) != 3 or not out.isalpha():
        raise Rejected("currency", "invalid_currency")
    return out


def choice(value: Any, field: str, allowed: tuple[str, ...], code: str) -> str:
    if value not in allowed:
        raise Rejected(field, code)
    return value
