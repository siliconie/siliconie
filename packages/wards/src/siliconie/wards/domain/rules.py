"""Checks on what people give, and how nights are counted, free of storage."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from .errors import Rejected

CENT = Decimal("0.01")


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def choice(value: Any, name: str, allowed: tuple[str, ...], code: str) -> str:
    out = str(value or "").strip().lower()
    if out not in allowed:
        raise Rejected(name, code)
    return out


def nightly(value: Any) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, ValueError, TypeError):
        raise Rejected("nightly", "invalid_nightly_charge") from None
    if not Decimal("0") <= out <= Decimal("100000000"):
        raise Rejected("nightly", "invalid_nightly_charge")
    return out


def nights(start: datetime, end: datetime, tz: ZoneInfo) -> int:
    """Midnights passed between two moments where the place is."""
    return max(0, (end.astimezone(tz).date() - start.astimezone(tz).date()).days)


def stays(moves: list[dict], end: datetime, tz: ZoneInfo) -> tuple[int, list[tuple[str, int]]]:
    """The nights of a stay, and how many were spent in each ward in the order they were. A stay that passes no
    midnight counts one night, in the last ward."""
    spans = []
    for i, m in enumerate(moves):
        start = datetime.fromisoformat(m["at"])
        stop = datetime.fromisoformat(moves[i + 1]["at"]) if i + 1 < len(moves) else end
        spans.append((m["ward"], nights(start, stop, tz)))
    if spans and not sum(n for _, n in spans):
        spans[-1] = (spans[-1][0], 1)
    by_ward: dict[str, int] = {}
    for ward, n in spans:
        if n:
            by_ward[ward] = by_ward.get(ward, 0) + n
    return sum(by_ward.values()), list(by_ward.items())
