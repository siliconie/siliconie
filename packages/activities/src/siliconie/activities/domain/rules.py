"""Activities' rules, apart from any storage."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

MOST_PEOPLE = 20
NO_DUE = (e.NOTE,)  # a note says what happened; it is done when kept


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def long_text(value: Any, field: str, most: int = 10000) -> str:
    found = str(value or "").strip()
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_activity_kind")
    return value


def direction(kind: str, value: Any) -> str:
    found = str(value or "")
    if found and (found not in (e.INBOUND, e.OUTBOUND) or kind not in (e.CALL, e.EMAIL, e.MESSAGE)):
        raise Rejected("direction", "invalid_activity_direction")
    return found


def minutes(value: Any, field: str, most: int) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= most:
        raise Rejected(field, "out_of_range")
    return value


def due(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        found = value
    else:
        try:
            found = datetime.fromisoformat(str(value))
        except ValueError:
            raise Rejected("due_at", "invalid_datetime") from None
    if found.tzinfo is None:
        raise Rejected("due_at", "needs_time_zone")
    return found


def may_change(a: e.Activity) -> None:
    if a.status != e.OPEN:
        raise Refused("activity_closed")


def overdue(a: e.Activity, at: datetime) -> bool:
    return a.status == e.OPEN and a.due_at is not None and a.due_at < at
