"""Tracking's rules: milestone codes and notes, and which positions are worth keeping."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .errors import Rejected

_CODE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
MAX_NOTE = 500
MAX_ACCURACY_M = 100_000.0
MIN_GAP = timedelta(seconds=5)  # a position closer in time to the last one than this is not kept
MAX_TRAIL = 500


def code(value: Any) -> str:
    if not isinstance(value, str) or not _CODE.match(value):
        raise Rejected("code", "invalid_milestone_code")
    return value


def note(value: Any) -> str:
    found = " ".join(str(value or "").split())
    if len(found) > MAX_NOTE:
        raise Rejected("note", "too_long")
    return found


def accuracy(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= MAX_ACCURACY_M:
        raise Rejected("accuracy_m", "invalid")
    return float(value)


def worth_keeping(last_at: datetime | None, at: datetime) -> bool:
    return last_at is None or at - last_at >= MIN_GAP
