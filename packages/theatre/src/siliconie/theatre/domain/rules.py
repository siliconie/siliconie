"""Checks on what people give, the safety checklist and clashing bookings, free of storage."""
from __future__ import annotations

from datetime import datetime, timedelta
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


def minutes(value: Any) -> int:
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected("minutes", "invalid_operation_minutes") from None
    if not 5 <= out <= 24 * 60:
        raise Rejected("minutes", "invalid_operation_minutes")
    return out


def answers(phase: str, given: Any) -> dict[str, str]:
    """Every item of the phase answered yes, or n/a where it may not apply. Anything else is refused, so the
    patient doesn't go on until it's put right."""
    items = e.CHECKLIST[phase]
    if not isinstance(given, dict) or set(given) != set(items):
        raise Rejected("answers", "answer_every_check")
    out = {}
    for item, na_allowed in items.items():
        a = str(given[item] or "").strip().lower()
        if a not in ("yes", "no", "na") or (a == "na" and not na_allowed):
            raise Rejected("answers", "answer_every_check")
        out[item] = a
    return out


def clashes(start: datetime, mins: int, others: list[e.Operation], skip: Any = None) -> bool:
    end = start + timedelta(minutes=mins)
    for o in others:
        if o.id == skip or o.status not in e.OPEN or o.scheduled_at is None:
            continue
        if o.scheduled_at < end and start < o.scheduled_at + timedelta(minutes=o.minutes):
            return True
    return False


def blood_loss(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected("blood_loss_ml", "invalid_blood_loss") from None
    if not 0 <= out <= 20000:
        raise Rejected("blood_loss_ml", "invalid_blood_loss")
    return out
