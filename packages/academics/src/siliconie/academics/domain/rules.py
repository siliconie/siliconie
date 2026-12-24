"""Academics' rules: what a value may be."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

CODE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{0,19}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = " ".join(str(value or "").split())
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def code(value: Any, field: str = "code") -> str:
    said = str(value or "").strip().upper()
    if not said:
        raise Rejected(field, "required")
    if not CODE.match(said):
        raise Rejected(field, "invalid_academic_code")
    return said


def whole(value: Any, field: str, low: int, high: int) -> int:
    try:
        found = int(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid") from None
    if not low <= found <= high or str(value).strip() not in (str(found), f"{found}.0"):
        raise Rejected(field, "out_of_range")
    return found


def amount(value: Any, field: str, high: int) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or found < 0 or found > high:
        raise Rejected(field, "out_of_range")
    return found.quantize(Decimal("0.01"))


def span(start: date, end: date) -> None:
    if end < start:
        raise Rejected("end_on", "period_ends_before_start")
    if (end - start).days > 800:
        raise Rejected("end_on", "term_too_long")


def overlaps(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    return a_start <= b_end and b_start <= a_end


def class_name(stage_label: str, stage: int, label: str) -> str:
    return " ".join(p for p in (stage_label, str(stage), label) if p)
