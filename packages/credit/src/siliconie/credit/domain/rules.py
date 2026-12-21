"""Credit's rules, apart from any storage."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
_PHONE = re.compile(r"^\+?[0-9]{6,15}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def amount(value: Any, field: str = "amount", *, signed: bool = False, zero: bool = False) -> Decimal:
    """Money to the cent; never rounded. Above zero, unless told otherwise."""
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "credit_bad_amount") from None
    if not found.is_finite() or abs(found) > e.MOST or found != found.quantize(CENT):
        raise Rejected(field, "credit_bad_amount")
    if (found == 0 and not zero) or (found < 0 and not signed):
        raise Rejected(field, "credit_bad_amount")
    return found.quantize(CENT)


def text(value: Any, field: str, most: int, *, required: bool = False, lines: bool = False) -> str:
    found = str(value or "").strip() if lines else " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def phone(value: Any) -> str:
    found = re.sub(r"[\s().\-]", "", str(value or ""))
    if found and not _PHONE.match(found):
        raise Rejected("phone", "credit_bad_phone")
    return found


def email(value: Any) -> str:
    found = str(value or "").strip().lower()
    if found and (len(found) > 254 or not _EMAIL.match(found)):
        raise Rejected("email", "credit_bad_email")
    return found


def may_owe_more(c: e.Customer, more: Decimal) -> None:
    """The rule that matters most: credit never takes a customer past their limit."""
    if c.closed:
        raise Refused("credit_closed")
    if c.frozen:
        raise Refused("credit_frozen")
    if c.balance + more > c.limit:
        raise Refused("credit_over_limit")


def may_owe_less(c: e.Customer, less: Decimal, *, keep_extra: bool) -> None:
    """More than they owe is nearly always a slip of the finger. Kept as an advance only when somebody says so."""
    if less > max(c.balance, e.ZERO) and not keep_extra:
        raise Refused("credit_more_than_owed")


def used(balance: Decimal, limit: Decimal) -> int:
    if limit <= 0 or balance <= 0:
        return e.FINE
    if balance >= limit:
        return e.FULL
    return e.NEAR if balance * 100 >= limit * e.NEAR_PERCENT else e.FINE
