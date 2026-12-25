"""Tour rules: checking values, prices and what a cancellation gives back."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def money(value: Any, name: str) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("100000000"):
        raise Rejected(name, "out_of_range")
    return out


def whole(value: Any, name: str, low: int, high: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise Rejected(name, "invalid") from None
    if not low <= n <= high:
        raise Rejected(name, "out_of_range")
    return n


def words(value: Any, name: str, most: int = 30, limit: int = 200) -> list[str]:
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > most:
        raise Rejected(name, "invalid")
    return [t for t in (text(v, name, limit) for v in value) if t]


def itinerary(value: Any, days: int) -> list[dict]:
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > days:
        raise Rejected("itinerary", "invalid_itinerary")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("itinerary", "invalid_itinerary")
        day = whole(x.get("day"), "itinerary", 1, days)
        out.append({"day": day, "title": text(x.get("title"), "itinerary", 120, needed=True),
                    "description": text(x.get("description"), "itinerary", 2000)})
    return sorted(out, key=lambda y: y["day"])


def cancellation(value: Any) -> list[dict]:
    """Steps such as [{"days_before": 30, "refund_percent": 100}, {"days_before": 7, "refund_percent": 50}]."""
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > 10:
        raise Rejected("cancellation", "invalid_cancellation_policy")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("cancellation", "invalid_cancellation_policy")
        out.append({"days_before": whole(x.get("days_before"), "cancellation", 0, 365),
                    "refund_percent": whole(x.get("refund_percent"), "cancellation", 0, 100)})
    return sorted(out, key=lambda y: -y["days_before"])


def refund_percent(policy: list[dict], days_before: int) -> int:
    """The first step the cancellation is early enough for; nothing when none."""
    for x in policy:
        if days_before >= x["days_before"]:
            return x["refund_percent"]
    return 0


def share(amount: Decimal, pct: int) -> Decimal:
    return (amount * Decimal(pct) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def travellers(value: Any, count: int) -> list[dict]:
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > count:
        raise Rejected("travellers", "too_many_travellers")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("travellers", "invalid")
        age = x.get("age")
        out.append({"name": text(x.get("name"), "travellers", 120, needed=True),
                    "age": whole(age, "travellers", 0, 120) if age not in (None, "") else None,
                    "nationality": text(x.get("nationality"), "travellers", 60)})
    return out
