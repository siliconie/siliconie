"""Compensation's rules: what a value may be, and pay counted by the month."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import PER_MONTH
from .errors import Rejected

CENT = Decimal("0.01")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def money(value: Any, field: str, *, needed: bool = False) -> Decimal | None:
    if value in (None, ""):
        if needed:
            raise Rejected(field, "required")
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_pay") from None
    if not found.is_finite() or found < 0 or found >= Decimal("1e13") or found != found.quantize(CENT):
        raise Rejected(field, "invalid_pay")
    return found.quantize(CENT)


def percent(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_share") from None
    if not found.is_finite() or not 0 <= found <= 100:
        raise Rejected(field, "invalid_share")
    return found.quantize(CENT)


def currency(value: Any) -> str:
    said = text(value, "currency", 3).upper()
    if not re.fullmatch(r"[A-Z]{3}", said):
        raise Rejected("currency", "invalid_currency")
    return said


def monthly(amount: Decimal, frequency: str) -> Decimal:
    """What a line comes to in a month; a bonus paid once counts nothing."""
    return (amount * PER_MONTH[frequency]).quantize(CENT) if frequency in PER_MONTH else Decimal("0.00")


def dependants(value: Any, most: int) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > most:
        raise Rejected("dependants", "too_many_dependants")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("dependants", "too_many_dependants")
        out.append({"name": text(x.get("name"), "dependants", 200, needed=True),
                    "relation": text(x.get("relation"), "dependants", 50)})
    return out
