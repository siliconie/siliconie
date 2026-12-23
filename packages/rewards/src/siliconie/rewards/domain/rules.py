"""Checking points and rewards, free of storage."""
from __future__ import annotations

import re
from typing import Any

from . import entities as e
from .errors import Rejected

CODE = re.compile(r"^[a-z][a-z0-9_]{1,29}$")


def code(value: Any) -> str:
    out = str(value or "").strip().lower()
    if not CODE.match(out):
        raise Rejected("code", "invalid_points_code")
    return out


def name(value: Any, field: str = "name") -> str:
    out = str(value or "").strip()
    if not out or len(out) > 120:
        raise Rejected(field, "required")
    return out


def count(value: Any, field: str, *, zero: bool = False) -> int:
    try:
        out = int(str(value))
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_points") from None
    if out < (0 if zero else 1) or out > e.MOST_AT_ONCE:
        raise Rejected(field, "invalid_points")
    return out


def maybe(value: Any, field: str) -> int | None:
    return None if value in (None, "") else count(value, field, zero=True)
