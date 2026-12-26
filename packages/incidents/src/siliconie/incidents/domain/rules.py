"""Checks on what people give, and what must be reported, free of storage."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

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


def people(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > 50:
        raise Rejected("people", "invalid_person_involved")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("people", "invalid_person_involved")
        try:
            pid = str(UUID(str(x["person"]))) if x.get("person") else None
            days = int(Decimal(str(x.get("days_lost") or 0)))
        except (InvalidOperation, ValueError):
            raise Rejected("people", "invalid_person_involved") from None
        if days < 0 or days > 3650:
            raise Rejected("people", "invalid_person_involved")
        role = str(x.get("role") or "involved").strip().lower()
        treatment = str(x.get("treatment") or "none").strip().lower()
        if role not in e.ROLES or treatment not in e.TREATMENTS:
            raise Rejected("people", "invalid_person_involved")
        out.append({"name": text(x.get("name"), "people", 120, needed=True), "person": pid, "role": role,
                    "injury": text(x.get("injury"), "people", 300), "treatment": treatment, "days_lost": days})
    return out


def photos(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise Rejected("photos", "invalid_photos")
    try:
        return [str(UUID(str(x))) for x in value]
    except ValueError:
        raise Rejected("photos", "invalid_photos") from None


def lost_time(i: e.Incident) -> int:
    return sum(p["days_lost"] for p in i.people)


def must_report(i: e.Incident, threshold: int) -> bool:
    """A death, a serious or worse incident, a dangerous occurrence, a hospital stay, or more days lost than the
    place's threshold."""
    return (i.severity in e.SERIOUS or i.kind == "dangerous_occurrence"
            or any(p["treatment"] in ("hospital", "died") for p in i.people)
            or any(p["days_lost"] > threshold for p in i.people))
