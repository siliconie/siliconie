"""Cases' rules, apart from any storage."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

DEFAULT_TARGETS = {e.URGENT: [1, 4], e.HIGH: [4, 8], e.MEDIUM: [8, 24], e.LOW: [24, 72]}  # hours: respond, resolve


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def long_text(value: Any, field: str, most: int = 20000, *, needed: bool = False) -> str:
    found = str(value or "").strip()
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def priority(value: Any) -> str:
    if value not in e.PRIORITIES:
        raise Rejected("priority", "invalid_case_priority")
    return value


def category(value: Any) -> str:
    return text(value, "category", 60).lower()


def targets(setting: Any, of: str) -> tuple[float, float]:
    """Hours to respond and to resolve at a priority, from the place's setting, else the defaults."""
    found = (setting or {}).get(of) if isinstance(setting, dict) else None
    if not (isinstance(found, list) and len(found) == 2 and all(
            isinstance(h, (int, float)) and not isinstance(h, bool) and 0 < h <= 24 * 365 for h in found)):
        found = DEFAULT_TARGETS[of]
    return float(found[0]), float(found[1])


def plan(c: e.Case, setting: Any, start: datetime) -> None:
    """Targets from ``start``: a new case, or one whose priority changed (those already met stay met)."""
    respond, resolve = targets(setting, c.priority)
    if c.responded_at is None:
        c.respond_by = start + timedelta(hours=respond)
    if c.resolved_at is None:
        c.resolve_by = c.created_at + timedelta(hours=resolve) if c.created_at else start + timedelta(hours=resolve)


def move(c: e.Case, to: str, at: datetime) -> None:
    if to not in e.STATUSES:
        raise Rejected("status", "invalid_case_status")
    if to == c.status:
        return
    if to not in e.MOVES.get(c.status, ()):
        raise Refused("case_cannot_move")
    if c.status == e.NEW and c.responded_at is None:
        c.responded_at = at
    if to == e.RESOLVED:
        c.resolved_at = at
    elif to == e.CLOSED:
        c.closed_at = at
        c.resolved_at = c.resolved_at or at
    elif c.status in e.DONE:  # opened again: it has to be resolved once more
        c.resolved_at, c.closed_at, c.resolution = None, None, ""
    c.status = to


def may_change(c: e.Case) -> None:
    if c.status == e.CLOSED:
        raise Refused("case_closed")


def missed(c: e.Case, target: str, at: datetime) -> bool:
    """Whether the target was missed by ``at``, and not marked missed yet."""
    if target == e.RESPOND:
        return c.responded_at is None and c.respond_missed_at is None and c.respond_by is not None \
            and c.respond_by <= at
    return c.resolved_at is None and c.resolve_missed_at is None and c.resolve_by is not None and c.resolve_by <= at


EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")


def contact(given: dict[str, Any]) -> dict[str, str]:
    """Who wrote in through a contact form: a name, and an email or a phone to answer them on."""
    name = text(given.get("name"), "name", 120, needed=True)
    email = str(given.get("email") or "").strip().lower()
    if email and not EMAIL.match(email):
        raise Rejected("email", "invalid_contact_email")
    phone = text(given.get("phone"), "phone", 40)
    if not email and not phone:
        raise Rejected("email", "contact_way_needed")
    return {k: v for k, v in {"name": name, "email": email, "phone": phone,
                              "company": text(given.get("company"), "company", 200)}.items() if v}
