"""Compensation's ports: its store, staff and their jobs' pay ranges, ratings, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Benefits, Changes, Lines, Plans


@contract
class Store(Contract):
    """Where compensation keeps its records. Infrastructure brings the Django store."""

    name = "compensation.store"
    mode = Mode.ONE

    lines: Lines
    changes: Changes
    plans: Plans
    benefits: Benefits


@contract
class Staff(Contract):
    """Who manages whom, and a person's job's pay range, from packages that keep staff (employment, positions)."""

    name = "compensation.staff"
    mode = Mode.ALL

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return []

    def pay_range(self, place: UUID, person: UUID) -> dict[str, Any] | None:
        """{"pay_min", "pay_max", "currency", "job"} of their current position's job, or None."""
        return None


@contract
class Ratings(Contract):
    """How someone was last rated, from a package that reviews people (appraisals)."""

    name = "compensation.ratings"
    mode = Mode.ALL

    def last(self, place: UUID, person: UUID) -> dict[str, Any] | None:
        return None


def store() -> Store:
    return registry.one("compensation.store")


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("compensation.staff"):
        out += [p for p in source.team_of(place, manager) if p not in out]
    return out


def pay_range(place: UUID, person: UUID) -> dict[str, Any] | None:
    for source in registry.active("compensation.staff"):
        found = source.pay_range(place, person)
        if found is not None:
            return found
    return None


def last_rating(place: UUID, person: UUID) -> dict[str, Any] | None:
    for source in registry.active("compensation.ratings"):
        found = source.last(place, person)
        if found is not None:
            return found
    return None


def now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    return now().date()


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
