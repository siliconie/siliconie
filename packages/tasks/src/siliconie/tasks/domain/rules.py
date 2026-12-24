"""Rules about tasks, free of storage."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise Rejected(field, "invalid") from None


def hours(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        out = Decimal(str(value)).quantize(Decimal("0.1"))
    except InvalidOperation:
        raise Rejected("estimate_hours", "invalid") from None
    if not Decimal("0") <= out <= Decimal("10000"):
        raise Rejected("estimate_hours", "out_of_range")
    return out


def tags(value: Any) -> list[str]:
    out: list[str] = []
    for t in value or []:
        tag = text(t, "tags", 30, needed=True).lower()
        if tag not in out:
            out.append(tag)
    if len(out) > e.MOST_TAGS:
        raise Rejected("tags", "too_many_tags")
    return out


def checklist(value: Any, before: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """A checklist as given: items keep their ids when given back, new ones get one."""
    known = {str(i["id"]) for i in before or []}
    out = []
    for item in value or []:
        if isinstance(item, str):
            item = {"text": item}
        if not isinstance(item, dict):
            raise Rejected("checklist", "invalid_item")
        key = str(item.get("id") or "")
        out.append({"id": key if key in known else str(uuid.uuid4()),
                    "text": text(item.get("text"), "checklist", 300, needed=True), "done": bool(item.get("done"))})
    if len(out) > e.MOST_ITEMS:
        raise Rejected("checklist", "too_many_items")
    return out


def dates(t: e.Task) -> None:
    if t.start_on and t.due_on and t.due_on < t.start_on:
        raise Rejected("due_on", "due_before_start")
