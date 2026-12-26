"""Checks on what people give, gestation, due dates and warning signs, free of storage."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def choice(value: Any, name: str, allowed: tuple[str, ...], code: str) -> str:
    out = str(value or "").strip().lower()
    if out not in allowed:
        raise Rejected(name, code)
    return out


def number(value: Any, name: str, low: float, high: float, *, whole: bool = True) -> Any:
    """A measurement within what a person can have: anything else is a typing mistake."""
    if value in (None, ""):
        return None
    try:
        out = int(value) if whole else round(float(value), 1)
    except (TypeError, ValueError):
        raise Rejected(name, "not_a_likely_value") from None
    if not low <= out <= high:
        raise Rejected(name, "not_a_likely_value")
    return out


def edd(lmp: date) -> date:
    """Naegele's rule: 280 days after the last period began."""
    return lmp + timedelta(days=280)


def weeks(lmp: date | None, edd_: date | None, on: date) -> int | None:
    start = lmp or (edd_ - timedelta(days=280) if edd_ else None)
    return None if start is None else max(0, (on - start).days // 7)


def next_contact(lmp: date | None, edd_: date | None, on: date) -> date | None:
    start = lmp or (edd_ - timedelta(days=280) if edd_ else None)
    if start is None:
        return None
    for w in e.CONTACT_WEEKS:
        due = start + timedelta(weeks=w)
        if due > on + timedelta(days=6):
            return due
    return None


def flags(c: e.Contact) -> list[str]:
    out = []
    if (c.systolic or 0) >= 140 or (c.diastolic or 0) >= 90:
        out.append("high_blood_pressure")
    if c.fetal_heart_rate is not None and not 110 <= c.fetal_heart_rate <= 160:
        out.append("fetal_heart_rate")
    if c.presentation in ("breech", "transverse") and (c.weeks or 0) >= 36:
        out.append("malpresentation")
    return out
