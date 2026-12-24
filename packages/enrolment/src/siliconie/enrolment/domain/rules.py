"""Enrolment's rules: what a value may be."""
from __future__ import annotations

import re
from typing import Any

from .errors import Rejected

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE = re.compile(r"^\+?[0-9 ()-]{6,20}$")
NUMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9./-]{0,29}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = " ".join(str(value or "").split()) if most <= 200 else str(value or "").strip()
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


def number(value: Any) -> str:
    said = str(value or "").strip().upper()
    if not NUMBER.match(said):
        raise Rejected("number", "invalid_student_number")
    return said
