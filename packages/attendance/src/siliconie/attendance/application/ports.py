"""Attendance's ports: its store, who manages whom, people's shifts, their leave, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Days, Overtimes, Sheets

TIME_ZONE = "attendance.time_zone"


@contract
class Store(Contract):
    """Where attendance keeps its records. Infrastructure brings the Django store."""

    name = "attendance.store"
    mode = Mode.ONE

    days: Days
    overtimes: Overtimes
    sheets: Sheets


@contract
class People(Contract):
    """Who works in a place and who manages them, from a package that knows (employment)."""

    name = "attendance.people"
    mode = Mode.ALL

    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return None

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return []

    def everyone(self, place: UUID) -> list[UUID]:
        """The people expected at work here, for counting who is absent."""
        return []


@contract
class Schedule(Contract):
    """When a person's work starts on a day, from a package that plans shifts (roster)."""

    name = "attendance.schedule"
    mode = Mode.ALL

    def start_of(self, place: UUID, person: UUID, start: datetime, end: datetime) -> datetime | None:
        """The start of their first shift between two moments, or None if they have none."""
        return None


@contract
class Away(Contract):
    """A person's days off, from a package that keeps leave."""

    name = "attendance.away"
    mode = Mode.ALL

    def days_off(self, place: UUID, person: UUID, start: date, end: date) -> set[date]:
        return set()

    def holidays(self, place: UUID, start: date, end: date) -> set[date]:
        return set()


def store() -> Store:
    return registry.one("attendance.store")


def approver_of(place: UUID, person: UUID) -> UUID | None:
    for source in registry.active("attendance.people"):
        found = source.approver_of(place, person)
        if found is not None and found != person:
            return found
    return None


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("attendance.people"):
        out.extend(p for p in source.team_of(place, manager) if p not in out and p != manager)
    return out


def everyone(place: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("attendance.people"):
        out.extend(p for p in source.everyone(place) if p not in out)
    return out


def shift_start(place: UUID, person: UUID, start: datetime, end: datetime) -> datetime | None:
    found = [s for x in registry.active("attendance.schedule") if (s := x.start_of(place, person, start, end))]
    return min(found) if found else None


def days_off(place: UUID, person: UUID, start: date, end: date) -> set[date]:
    out: set[date] = set()
    for source in registry.active("attendance.away"):
        out |= source.days_off(place, person, start, end)
    return out


def holidays(place: UUID, start: date, end: date) -> set[date]:
    out: set[date] = set()
    for source in registry.active("attendance.away"):
        out |= source.holidays(place, start, end)
    return out


def zone(ctx: Any) -> ZoneInfo:
    try:
        return ZoneInfo(str(ctx.settings(TIME_ZONE) or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def now() -> datetime:
    return datetime.now(timezone.utc)


def today(ctx: Any) -> date:
    """Today where the place is."""
    return now().astimezone(zone(ctx)).date()


def as_uuid(value: Any, field: str) -> UUID | None:
    if value in (None, ""):
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Rejected(field, "invalid") from None


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        raise Conflict(code=exc.code) from None
