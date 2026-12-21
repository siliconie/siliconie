"""Pos's rules, apart from any storage."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
STEP = Decimal("0.001")
MOST_QUANTITY = Decimal("1000000")


def money(value: Any, field: str) -> Decimal:
    """Money handed over: 0 or more, to the cent; never rounded."""
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "pos_bad_amount") from None
    if not found.is_finite() or found < 0 or found > e.MOST or found != found.quantize(CENT):
        raise Rejected(field, "pos_bad_amount")
    return found.quantize(CENT)


def quantity(value: Any, field: str) -> Decimal:
    """Above zero, with at most 3 decimals: kilos and litres work."""
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "pos_bad_quantity") from None
    if not found.is_finite() or found <= 0 or found >= MOST_QUANTITY or found != found.quantize(STEP):
        raise Rejected(field, "pos_bad_quantity")
    return found.quantize(STEP)


def wanted(lines: Any) -> list[tuple[str, Decimal]]:
    """The till's lines: a variant and a quantity each; the same variant twice is added up."""
    if not isinstance(lines, Sequence) or isinstance(lines, (str, bytes)) or not lines:
        raise Rejected("lines", "required")
    if len(lines) > e.MAX_LINES:
        raise Rejected("lines", "pos_too_many_lines")
    out: dict[str, Decimal] = {}
    for i, raw in enumerate(lines):
        if not isinstance(raw, Mapping) or not str(raw.get("variant") or "").strip():
            raise Rejected(f"lines.{i}.variant", "required")
        key = str(raw["variant"]).strip()
        out[key] = out.get(key, Decimal(0)) + quantity(raw.get("quantity", 1), f"lines.{i}.quantity")
    return list(out.items())


def line_total(unit_price: Decimal, qty: Decimal) -> Decimal:
    """A weighed line's total comes to the nearest cent, half up, as a shop rounds it at the till."""
    return (unit_price * qty).quantize(CENT, rounding=ROUND_HALF_UP)


def reference(value: Any) -> str:
    found = str(value or "").strip()
    if not found:
        raise Rejected("reference", "required")
    if len(found) > 64 or any(c.isspace() for c in found):
        raise Rejected("reference", "pos_bad_reference")
    return found


def sold_at(value: datetime | None, now: datetime) -> datetime:
    """When the till rang it up: now, or earlier for a sale it held without a connection, but not too long ago."""
    if value is None:
        return now
    if value.tzinfo is None:
        raise Rejected("sold_at", "pos_needs_timezone")
    if value > now + timedelta(minutes=5):
        raise Rejected("sold_at", "pos_in_the_future")
    if value < now - timedelta(days=e.OFFLINE_DAYS):
        raise Rejected("sold_at", "pos_too_old")
    return value


def cash(total: Decimal, tendered: Decimal | None) -> tuple[Decimal, Decimal]:
    """What was handed over and the change. Nothing said: the exact amount."""
    given = total if tendered is None else tendered
    if given < total:
        raise Refused("pos_not_enough_cash")
    return given, given - total


def voidable(s: e.Sale) -> None:
    if s.status == e.VOIDED:
        raise Refused("pos_already_voided")
    if s.status == e.FAILED:
        raise Refused("pos_sale_failed")
