"""Checks on what people give, free of storage."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from . import entities as e
from .errors import Rejected

_ICD10 = re.compile(r"^[A-TV-Z][0-9][0-9AB](\.[0-9A-TV-Z]{1,4})?$")
_PHONE = re.compile(r"^\+?[0-9]{9,15}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def day(value: Any, name: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid_date") from None


def birth(value: Any, today: date) -> date | None:
    found = day(value, "date_of_birth")
    # A day ahead is allowed: the date is the place's, which can be a day past the server's (UTC) date.
    if found is not None and (found > today + timedelta(days=1) or found.year < today.year - 130):
        raise Rejected("date_of_birth", "invalid_date_of_birth")
    return found


def sex(value: Any) -> str:
    out = str(value or "unknown").strip().lower()
    if out not in e.SEXES:
        raise Rejected("sex", "invalid_patient_sex")
    return out


def phone(value: Any, name: str = "phone") -> str:
    out = re.sub(r"[\s().\-]", "", str(value or ""))
    if out and not _PHONE.match(out):
        raise Rejected(name, "invalid_phone")
    return out


def email(value: Any) -> str:
    out = str(value or "").strip().lower()
    if out and (not _EMAIL.match(out) or len(out) > 200):
        raise Rejected("email", "invalid_email")
    return out


def blood_group(value: Any) -> str:
    out = str(value or "").strip().upper()
    if out and out not in e.BLOOD_GROUPS:
        raise Rejected("blood_group", "invalid_blood_group")
    return out


def kin(value: Any) -> list[dict]:
    out = []
    for k in value or []:
        if not isinstance(k, dict):
            raise Rejected("next_of_kin", "invalid")
        out.append({"name": text(k.get("name"), "next_of_kin", 120, needed=True),
                    "relation": text(k.get("relation"), "next_of_kin", 40),
                    "phone": phone(k.get("phone"), "next_of_kin")})
    if len(out) > 5:
        raise Rejected("next_of_kin", "too_many")
    return out


def allergies(value: Any) -> list[dict]:
    out = []
    for a in value or []:
        if not isinstance(a, dict):
            raise Rejected("allergies", "invalid_allergy")
        severity = str(a.get("severity") or "moderate").strip().lower()
        if severity not in e.SEVERITIES:
            raise Rejected("allergies", "invalid_allergy")
        out.append({"substance": text(a.get("substance"), "allergies", 120, needed=True),
                    "reaction": text(a.get("reaction"), "allergies", 200), "severity": severity})
    if len(out) > 50:
        raise Rejected("allergies", "too_many")
    return out


def code(value: Any) -> str:
    out = str(value or "").strip().upper()
    if out and not _ICD10.match(out):
        raise Rejected("conditions", "invalid_icd10")
    return out


def conditions(value: Any) -> list[dict]:
    out = []
    for c in value or []:
        if not isinstance(c, dict):
            raise Rejected("conditions", "invalid_condition")
        since = day(c.get("since"), "conditions")
        out.append({"name": text(c.get("name"), "conditions", 160, needed=True), "code": code(c.get("code")),
                    "since": since.isoformat() if since else "", "note": text(c.get("note"), "conditions", 500)})
    if len(out) > 100:
        raise Rejected("conditions", "too_many")
    return out


def age(born: date | None, today: date) -> int | None:
    if born is None:
        return None
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def number(value: Any) -> str:
    out = text(value, "number", 40)
    if out and not re.match(r"^[A-Za-z0-9][A-Za-z0-9/._\-]*$", out):
        raise Rejected("number", "invalid_patient_number")
    return out
