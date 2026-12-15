"""Settlement's rules: amounts, and the net between two places."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Rejected

CENT = Decimal("0.01")
_KIND = re.compile(r"^[a-z][a-z0-9_.]{0,59}$")


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def amount(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise Rejected("amount", "invalid")
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected("amount", "invalid") from None
    if not found.is_finite() or found <= 0 or found > Decimal("1000000000000"):
        raise Rejected("amount", "invalid")
    return found.quantize(CENT, rounding=ROUND_HALF_UP)


def currency(value: Any) -> str:
    found = text(value, "currency", 3, required=True).upper()
    if not re.fullmatch(r"[A-Z]{3}", found):
        raise Rejected("currency", "invalid")
    return found


def kind(value: Any) -> str:
    if not isinstance(value, str) or not _KIND.match(value):
        raise Rejected("kind", "invalid")
    return value


def method(value: Any) -> str:
    if value not in e.METHODS:
        raise Rejected("method", "invalid_payout_method")
    return value


def net(entries: list[e.Entry], place: UUID) -> Decimal:
    """What ``place`` owes the other side of these entries (negative: what it is owed)."""
    return sum((x.amount if x.payer == place else -x.amount for x in entries), e.ZERO)
