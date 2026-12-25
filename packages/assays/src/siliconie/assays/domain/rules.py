"""Assay rules: checking text, dates and results."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def day(value: Any, name: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return value if isinstance(value, date) else date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


def results(value: Any, most: int) -> list[dict]:
    if not isinstance(value, list) or not value or len(value) > most:
        raise Rejected("results", "invalid_assay_results")
    out, seen = [], set()
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("results", "invalid_assay_results")
        name = text(x.get("name"), "results", 60, needed=True)
        try:
            v = Decimal(str(x.get("value"))).normalize()
        except (InvalidOperation, ValueError):
            raise Rejected("results", "invalid_assay_results") from None
        if not v.is_finite() or v < 0 or name.lower() in seen:
            raise Rejected("results", "invalid_assay_results")
        seen.add(name.lower())
        out.append({"name": name, "value": format(v, "f"), "unit": text(x.get("unit"), "results", 20)})
    return out
