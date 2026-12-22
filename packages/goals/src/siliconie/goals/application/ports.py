"""Goals' ports: its store, who manages whom, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Checkins, Goals, Measures


@contract
class Store(Contract):
    """Where goals keeps its records. Infrastructure brings the Django store."""

    name = "goals.store"
    mode = Mode.ONE

    goals: Goals
    measures: Measures
    checkins: Checkins


@contract
class People(Contract):
    """Who manages whom in a place, from a package that knows (employment): a manager sets and agrees their
    team's goals."""

    name = "goals.people"
    mode = Mode.ALL

    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return None

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return []


def store() -> Store:
    return registry.one("goals.store")


def approver_of(place: UUID, person: UUID) -> UUID | None:
    for source in registry.active("goals.people"):
        found = source.approver_of(place, person)
        if found is not None and found != person:
            return found
    return None


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("goals.people"):
        out.extend(p for p in source.team_of(place, manager) if p not in out and p != manager)
    return out


def now() -> datetime:
    return datetime.now(timezone.utc)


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
