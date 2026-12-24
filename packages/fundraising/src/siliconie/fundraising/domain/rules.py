"""Rules about campaigns, free of storage."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def when(value: Any, field: str) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        found = value
    else:
        try:
            found = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            raise Rejected(field, "invalid") from None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def count(value: Any, field: str, *, low: int = 1, high: int = 1_000_000) -> int | None:
    if value in (None, ""):
        return None
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid") from None
    if not low <= out <= high:
        raise Rejected(field, "out_of_range")
    return out


def money(value: Any, field: str = "amount") -> Decimal:
    try:
        out = Decimal(str(value if value not in (None, "") else "0")).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise Rejected(field, "invalid") from None
    if out < 0 or out > Decimal("1000000000"):
        raise Rejected(field, "out_of_range")
    return out


def currency(value: Any) -> str:
    cur = str(value or "").upper()
    if len(cur) != 3 or not cur.isalpha():
        raise Rejected("currency", "invalid_currency")
    return cur


def launchable(c: e.Campaign) -> None:
    if c.goal <= 0:
        raise Rejected("goal", "set_a_goal")


def giveable(c: e.Campaign, amount: Decimal, at: datetime) -> None:
    if c.status != e.LIVE or (c.ends_at is not None and at > c.ends_at):
        raise Refused("campaign_not_open")
    if amount <= 0:
        raise Rejected("amount", "out_of_range")
    if c.minimum and amount < c.minimum:
        raise Rejected("amount", "below_minimum")
