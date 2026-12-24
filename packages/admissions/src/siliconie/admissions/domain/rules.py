"""Admissions' rules: what a value may be, and where an application may go next."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE = re.compile(r"^\+?[0-9 ()-]{6,20}$")

NEXT = {
    "review": e.UNDECIDED,
    "waitlist": (e.SUBMITTED, e.REVIEWING),
    "offer": e.UNDECIDED,
    "reject": (*e.UNDECIDED, e.OFFERED),
    "accept": (e.OFFERED,),
    "decline": (e.OFFERED,),
    "admit": (e.ACCEPTED,),
    "withdraw": e.LIVE,
}


def may(action: str, status: str) -> None:
    if status not in NEXT[action]:
        raise Refused(f"cannot_{action}_now")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def email(value: Any, field: str) -> str:
    said = text(value, field, 200).lower()
    if said and not EMAIL.match(said):
        raise Rejected(field, "invalid_email")
    return said


def phone(value: Any, field: str) -> str:
    said = text(value, field, 20)
    if said and not PHONE.match(said):
        raise Rejected(field, "invalid_phone")
    return said


def score(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected("score", "invalid") from None
    if not found.is_finite() or not Decimal(0) <= found <= Decimal(1000):
        raise Rejected("score", "out_of_range")
    return found.quantize(Decimal("0.01"))
