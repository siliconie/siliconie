"""Wallet's rules, apart from any storage."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def note(value: Any) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > 140:
        raise Rejected("note", "wallet_note_too_long")
    return text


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


def may_send(w: e.Wallet | None, balance: Decimal, value: Decimal, most: Decimal) -> None:
    """Sending to another person or to a phone: from an active wallet that holds enough, and at most ``most`` at
    once (0: no limit)."""
    why = may_pay(w, balance, value)
    if why:
        raise Refused(why)
    if most > 0 and value > most:
        raise Refused("wallet_send_over_limit")


def may_receive(w: e.Wallet, balance: Decimal, waiting: Decimal, more: Decimal, most: Decimal) -> None:
    """Money sent by another person: to an active wallet that may hold it."""
    if w.status != e.ACTIVE:
        raise Refused("wallet_recipient_frozen")
    if most > 0 and balance + waiting + more > most:
        raise Refused("wallet_recipient_over_limit")


def own_phone(typed: str, proved: list[str]) -> str | None:
    """Which of the phones the person proved they hold they typed: +255712345678, 255712345678 or 0712345678."""
    digits = re.sub(r"\D", "", typed or "").lstrip("0")
    if len(digits) < 7:
        return None
    for phone in proved:
        if re.sub(r"\D", "", phone).endswith(digits):
            return phone
    return None


def may_pay(w: e.Wallet | None, balance: Decimal, value: Decimal) -> str:
    """Why a payment from the wallet cannot go, or empty."""
    if w is None:
        return "wallet_none"
    if w.status != e.ACTIVE:
        return "wallet_frozen"
    if balance < value:
        return "wallet_short"
    return ""
