"""Checks on what people give, free of storage."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

CENT = Decimal("0.01")


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def day(value: Any, name: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid_date") from None


def money(value: Any, name: str, *, zero: bool = False) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid_amount") from None
    if out < 0 or (out == 0 and not zero) or out > Decimal("1000000000"):
        raise Rejected(name, "invalid_amount")
    return out


def items(given: Any) -> tuple[list[dict], Decimal]:
    if not isinstance(given, list) or not given:
        raise Rejected("items", "invalid_claim_item")
    if len(given) > 100:
        raise Rejected("items", "too_many")
    out, total = [], Decimal("0.00")
    for x in given:
        if not isinstance(x, dict):
            raise Rejected("items", "invalid_claim_item")
        try:
            q = int(x.get("quantity") or 1)
        except (TypeError, ValueError):
            raise Rejected("items", "invalid_claim_item") from None
        if not 1 <= q <= 10_000:
            raise Rejected("items", "invalid_claim_item")
        try:
            amount = money(x.get("amount"), "items")
        except Rejected:
            raise Rejected("items", "invalid_claim_item") from None
        out.append({"description": text(x.get("description"), "items", 200, needed=True),
                    "code": text(x.get("code"), "items", 40), "quantity": q, "amount": str(amount)})
        total += amount * q
    return out, total.quantize(CENT)


def covers(valid_from: date | None, valid_to: date | None, on: date) -> bool:
    return (valid_from is None or valid_from <= on) and (valid_to is None or on <= valid_to)


def percent(value: Any, name: str) -> int:
    try:
        n = int(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        raise Rejected(name, "invalid_copay") from None
    if not 0 <= n <= 100:
        raise Rejected(name, "invalid_copay")
    return n


def split(lines: list[dict], copay: int) -> tuple[Decimal, Decimal, Decimal]:
    """The total, the scheme's share and the patient's share of a visit's lines: the scheme pays covered lines
    less the co-payment, the patient the rest."""
    total = covered = Decimal("0.00")
    for x in lines:
        amount = Decimal(x["amount"]) * x["quantity"]
        total += amount
        if x["covered"]:
            covered += amount
    scheme = (covered * (100 - copay) / 100).quantize(CENT)
    return total.quantize(CENT), scheme, (total - scheme).quantize(CENT)
