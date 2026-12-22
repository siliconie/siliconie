"""Training's rules: what a value may be."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def number(value: Any, field: str, code: str, most: Decimal) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, code) from None
    if not found.is_finite() or found < 0 or found > most:
        raise Rejected(field, code)
    return found.quantize(Decimal("0.01"))


def currency(value: Any) -> str:
    said = text(value, "currency", 3).upper()
    if said and not re.fullmatch(r"[A-Z]{3}", said):
        raise Rejected("currency", "invalid_currency")
    return said


def skills(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > 20:
        raise Rejected("skills", "invalid_course_skills")
    out = []
    for x in value:
        level = x.get("level") if isinstance(x, dict) else None
        if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= 4 or not x.get("skill"):
            raise Rejected("skills", "invalid_course_skills")
        out.append({"skill": str(x["skill"]), "level": level})
    return out


def certificate(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    if not isinstance(value, dict):
        raise Rejected("certificate", "invalid_certificate")
    months = value.get("valid_months")
    if months is not None and (not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 240):
        raise Rejected("certificate", "invalid_certificate")
    return {"title": text(value.get("title"), "certificate", 200), "kind": str(value.get("kind") or "") or None,
            "valid_months": months}
