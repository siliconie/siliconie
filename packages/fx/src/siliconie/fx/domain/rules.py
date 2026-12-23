"""Checking and using rates, free of storage."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

CODE = re.compile(r"^[A-Z]{3}$")


def currency(value: Any, field: str) -> str:
    code = str(value or "").strip().upper()
    if not CODE.match(code):
        raise Rejected(field, "invalid_currency")
    return code


def rate(value: Any) -> Decimal:
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected("rate", "invalid_exchange_rate") from None
    if not out.is_finite() or out <= 0 or out.as_tuple().exponent < -12 or out > Decimal("1e12"):
        raise Rejected("rate", "invalid_exchange_rate")
    return out


def amount(value: Any) -> Decimal:
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected("amount", "invalid_fx_amount") from None
    if not out.is_finite() or abs(out) > Decimal("1e15"):
        raise Rejected("amount", "invalid_fx_amount")
    return out


def rounded(value: Decimal, code: str) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-e.EXPONENTS.get(code, 2)), rounding=ROUND_HALF_EVEN)
