"""Credentials' rules, free of storage."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected


def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    found = str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(field, "invalid_date") from None


def remind_days(value: Any) -> list[int]:
    """Days before the last day, the earliest reminder first."""
    if not isinstance(value, list) or len(value) > e.MAX_REMINDERS or any(
            isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 365 for d in value):
        raise Rejected("remind_days", "invalid_remind_days")
    return sorted(set(value), reverse=True)


def about(value: Any) -> str:
    if value not in e.ABOUT:
        raise Rejected("about", "invalid_credential_about")
    return value


def check_record(r: e.Record, kind: e.Kind | None) -> None:
    """Whether a record is whole: its days in order, and what its kind asks for."""
    if r.starts_on and r.expires_on and r.expires_on < r.starts_on:
        raise Rejected("expires_on", "credential_ends_before_start")
    if kind is None:
        if not r.title:
            raise Rejected("title", "required")
        return
    if kind.about not in (e.ANY, e.PERSON if r.person_id else e.PLACE):
        raise Rejected("kind", "credential_kind_not_for_this")
    for needed, value, field in ((kind.needs_expiry, r.expires_on, "expires_on"),
                                 (kind.needs_number, r.number, "number"), (kind.needs_file, r.file_id, "file")):
        if needed and not value:
            raise Rejected(field, "required")


def may_check(r: e.Record, place: UUID, person: UUID, *, works_there: bool) -> None:
    """Nobody checks their own: not what is about them, not what they recorded, not their own place's. A place may
    check what it keeps about its people, when somebody else recorded it."""
    if person in (r.person_id, r.created_by):
        raise Refused("credential_own")
    if not r.own and (r.person_id is None if r.container_id == place else works_there):
        raise Refused("credential_own")
    if r.status != e.ACTIVE:
        raise Refused("credential_withdrawn")


def finding(checks: Iterable[e.Check], record: UUID, path: Sequence[UUID]) -> e.Check | None:
    """The check that counts in a place: the latest one made there, else in the nearest place above it."""
    latest = {c.container_id: c for c in checks if c.record_id == record}  # the oldest first, so the last one stays
    return next((latest[p] for p in reversed(path) if p in latest), None)


def standing(kinds: Iterable[e.Kind], records: Sequence[e.Record], checks: Sequence[e.Check], path: Sequence[UUID],
             on: date) -> list[dict[str, Any]]:
    """For each needed kind, the best record there is for it on a day: one that holds before one that does not, one
    checked and found good before one nobody checked, and that before one found wanting."""
    out = []
    for k in kinds:
        best: tuple[Any, e.Record, e.Check | None] | None = None
        for r in records:
            if r.kind_id != k.id:
                continue
            found = finding(checks, r.id, path)
            worth = (_STATES.index(r.state(on)), 1 if found is None else 2 if found.passed else 0,
                     r.expires_on or date.max)
            if best is None or worth > best[0]:
                best = worth, r, found
        record, found = (best[1], best[2]) if best else (None, None)
        out.append({"kind": k, "record": record, "state": record.state(on) if record else e.MISSING,
                    "check": found})
    return out


_STATES = (e.WITHDRAWN, e.EXPIRED, e.NOT_STARTED, e.VALID)


def latest_by_place(checks: Iterable[e.Check]) -> list[e.Check]:
    found: Mapping[UUID, e.Check] = {c.container_id: c for c in checks}
    return list(found.values())
