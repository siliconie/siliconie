"""Hiring's rules: what a value may be."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STAGE = re.compile(r"^[a-z][a-z0-9_]{0,29}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def email(value: Any) -> str:
    said = text(value, "email", 200).lower()
    if said and not EMAIL.match(said):
        raise Rejected("email", "invalid_email")
    return said


def phone(value: Any) -> str:
    said = re.sub(r"[\s\-()]", "", text(value, "phone", 30))
    if said and not re.fullmatch(r"\+?\d{7,15}", said):
        raise Rejected("phone", "invalid_phone")
    return said


def money(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_pay") from None
    if not found.is_finite() or found < 0 or found >= Decimal("1e13"):
        raise Rejected(field, "invalid_pay")
    return found.quantize(Decimal("0.01"))


def currency(value: Any) -> str:
    said = text(value, "currency", 3).upper()
    if said and not re.fullmatch(r"[A-Z]{3}", said):
        raise Rejected("currency", "invalid_currency")
    return said


def stages(value: Any) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= 12:
        raise Rejected("stages", "invalid_stages")
    out = [str(s) for s in value]
    if len(set(out)) != len(out) or any(not STAGE.match(s) for s in out) or set(out) & {"hired", "rejected",
                                                                                         "withdrawn"}:
        raise Rejected("stages", "invalid_stages")
    return out


def strings(value: Any, field: str, most: int, longest: int) -> list[str]:
    if not isinstance(value, list) or len(value) > most:
        raise Rejected(field, "too_many")
    return [text(v, field, longest, needed=True) for v in value]
