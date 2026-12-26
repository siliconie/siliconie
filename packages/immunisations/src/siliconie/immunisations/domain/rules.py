"""Checks on what people give, and each patient's card, free of storage."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from . import entities as e
from .errors import Rejected

SOON_DAYS = 7  # a dose is "due" this many days before its day


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def code(value: Any) -> str:
    out = str(value or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,19}", out):
        raise Rejected("code", "invalid_vaccine_code")
    return out


def weeks(value: Any) -> list[int]:
    """Each dose's age in weeks, in order: 0 is at birth."""
    if not isinstance(value, list) or not 1 <= len(value) <= 10:
        raise Rejected("weeks", "invalid_dose_weeks")
    try:
        out = [int(w) for w in value]
    except (TypeError, ValueError):
        raise Rejected("weeks", "invalid_dose_weeks") from None
    if any(not 0 <= w <= 52 * 80 for w in out) or out != sorted(out):
        raise Rejected("weeks", "invalid_dose_weeks")
    return out


def card(vaccines: list[e.Vaccine], doses: list[e.Dose], born: date, today: date) -> list[dict[str, Any]]:
    """Every dose of every vaccine for a patient born on ``born``: when it is due, and given, overdue, due (within
    a week) or upcoming."""
    given = {(d.vaccine_id, d.dose): d for d in doses if d.status == e.GIVEN}
    out = []
    for v in vaccines:
        for n, w in enumerate(v.weeks, start=1):
            due = born + timedelta(weeks=w)
            d = given.get((v.id, n))
            if d is not None:
                state = "given"
            elif due < today:
                state = "overdue"
            elif due <= today + timedelta(days=SOON_DAYS):
                state = "due"
            else:
                state = "upcoming"
            out.append({"vaccine": v.id, "code": v.code, "name": v.name, "dose": n, "due_on": due, "status": state,
                        "given_on": d.given_on if d else None, "dose_id": d.id if d else None})
    return out
