"""Roster's rules: names, skills, and how long a shift may be."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .errors import Rejected

_SKILL = re.compile(r"^[a-z][a-z0-9_.]{0,39}$")
MAX_SKILLS = 30
LONGEST_SHIFT = timedelta(hours=24)


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def skills(values: Any) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > MAX_SKILLS:
        raise Rejected("skills", "invalid")
    for v in values:
        if not isinstance(v, str) or not _SKILL.match(v):
            raise Rejected("skills", "invalid_skill")
    return sorted(set(values))


def shift_times(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise Rejected("ends_at", "ends_before_start")
    if ends_at - starts_at > LONGEST_SHIFT:
        raise Rejected("ends_at", "shift_too_long")
