"""Claims' rules: what a claim may ask and say, and deciding it."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

CENT = Decimal("0.01")
MAX_FILES = 10


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_claim_kind")
    return value


def amount(value: Any, field: str = "amount", *, zero: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or found < 0 or (found == 0 and not zero) or found > Decimal("1000000000000"):
        raise Rejected(field, "invalid")
    return found.quantize(CENT, rounding=ROUND_HALF_UP)


def currency(value: Any) -> str:
    found = text(value, "currency", 3, required=True).upper()
    if not re.fullmatch(r"[A-Z]{3}", found):
        raise Rejected("currency", "invalid")
    return found


def files(values: Any) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > MAX_FILES:
        raise Rejected("files", "invalid")
    return list(dict.fromkeys(str(v) for v in values))


def approve(claim: e.Claim, value: Any) -> Decimal:
    """As much as was asked, or less; not more."""
    found = claim.amount if value in (None, "") else amount(value, zero=True)
    if found > claim.amount:
        raise Rejected("amount", "over_claimed")
    return found
