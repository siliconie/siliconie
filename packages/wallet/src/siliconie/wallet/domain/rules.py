"""Wallet's rules, apart from any storage."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def amount(value: Any, field: str = "amount") -> Decimal:
    """Money above zero, to the cent; never rounded."""
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "wallet_bad_amount") from None
    if not found.is_finite() or found <= 0 or found > e.MOST or found != found.quantize(CENT):
        raise Rejected(field, "wallet_bad_amount")
    return found.quantize(CENT)


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if not _CURRENCY.match(found):
        raise Rejected("currency", "invalid_currency")
    return found


def may_top_up(w: e.Wallet, balance: Decimal, waiting: Decimal, more: Decimal, most: Decimal) -> None:
    """A wallet holds at most ``most``, counting top-ups that may still come; 0 means no limit."""
    if w.status != e.ACTIVE:
        raise Refused("wallet_frozen")
    if most > 0 and balance + waiting + more > most:
        raise Refused("wallet_over_limit")


def may_pay(w: e.Wallet | None, balance: Decimal, value: Decimal) -> str:
    """Why a payment from the wallet cannot go, or empty."""
    if w is None:
        return "wallet_none"
    if w.status != e.ACTIVE:
        return "wallet_frozen"
    if balance < value:
        return "wallet_short"
    return ""
