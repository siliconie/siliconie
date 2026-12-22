"""Employment's rules, apart from any storage."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from . import entities as e
from .errors import Rejected

_PHONE = re.compile(r"^\+?[0-9 ()-]{6,20}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def long_text(value: Any, field: str, most: int = 20000) -> str:
    found = str(value or "").strip()
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def email(value: Any, field: str = "work_email") -> str:
    found = str(value or "").strip().lower()
    if found and (len(found) > 200 or not _EMAIL.match(found)):
        raise Rejected(field, "invalid_email")
    return found


def phone(value: Any, field: str) -> str:
    found = " ".join(str(value or "").split())
    if found and not _PHONE.match(found):
        raise Rejected(field, "invalid_phone")
    return found


def day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(field, "invalid_date") from None


def one_of(value: Any, allowed: tuple[str, ...], field: str, code: str) -> str:
    if value not in allowed:
        raise Rejected(field, code)
    return value


def window(start: date | None, end: date | None, field: str = "end_on") -> None:
    if start is not None and end is not None and end < start:
        raise Rejected(field, "ends_before_it_starts")


def number(value: Any) -> str:
    found = str(value or "").strip()
    if not found or len(found) > 30 or not re.match(r"^[A-Za-z0-9][A-Za-z0-9/_.-]*$", found):
        raise Rejected("number", "invalid_staff_number")
    return found


def next_number(prefix: str, n: int) -> str:
    return f"{prefix}{n:04d}"


def warning_live(w: e.Warning, today: date) -> bool:
    return not w.withdrawn and (w.expires_on is None or w.expires_on >= today)
