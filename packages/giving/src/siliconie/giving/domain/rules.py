"""Giving's rules: checking values, receipt numbers and statements."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import Gift
from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def amount(value: Any, name: str = "amount") -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out <= 0 or out > Decimal("10000000000"):
        raise Rejected(name, "out_of_range")
    return out


def day(value: Any, name: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


def number(prefix: str, n: int, year: int) -> str:
    """A receipt or statement number: R-2026-00001."""
    return f"{prefix}-{year}-{n:05d}"


def by_fund(gifts: Iterable[Gift], names: dict[Any, str]) -> list[dict[str, Any]]:
    """Totals per fund, biggest first."""
    out: dict[Any, dict[str, Any]] = {}
    for g in gifts:
        line = out.setdefault(g.fund_id, {"fund": g.fund_id, "name": names.get(g.fund_id, ""),
                                          "amount": Decimal("0"), "gifts": 0})
        line["amount"] += g.amount
        line["gifts"] += 1
    return sorted(out.values(), key=lambda x: (-x["amount"], x["name"]))
