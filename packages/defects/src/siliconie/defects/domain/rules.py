"""Checks on what people give, and the liability period's end, free of storage."""
from __future__ import annotations

import calendar
from datetime import date
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Rejected


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def priority(value: Any) -> str:
    out = str(value or "medium").strip().lower()
    if out not in e.PRIORITIES:
        raise Rejected("priority", "invalid_defect_priority")
    return out


def photos(value: Any, name: str = "photos") -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise Rejected(name, "invalid_photos")
    try:
        return [str(UUID(str(x))) for x in value]
    except ValueError:
        raise Rejected(name, "invalid_photos") from None


def about(value: Any) -> dict:
    if not isinstance(value, dict) or not str(value.get("kind") or "").strip():
        raise Rejected("about", "invalid_about")
    try:
        return {"kind": str(value["kind"]).strip(), "id": str(UUID(str(value.get("id"))))}
    except ValueError:
        raise Rejected("about", "invalid_about") from None


def key(a: dict) -> str:
    return f'{a["kind"]}:{a["id"]}' if a else ""


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))
