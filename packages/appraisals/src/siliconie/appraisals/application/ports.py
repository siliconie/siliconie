"""Appraisals' ports: its store, who manages whom, people's goals, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Cycles, Feedbacks, Plans, Reviews


@contract
class Store(Contract):
    """Where appraisals keeps its records. Infrastructure brings the Django store."""

    name = "appraisals.store"
    mode = Mode.ONE

    cycles: Cycles
    reviews: Reviews
    feedbacks: Feedbacks
    plans: Plans


@contract
class People(Contract):
    """Who works in a place and who manages them, from a package that knows (employment)."""

    name = "appraisals.people"
    mode = Mode.ALL

    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return None

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return []

    def everyone(self, place: UUID) -> list[UUID]:
        return []


@contract
class Goals(Contract):
    """A person's goals due in a period, from a package that keeps them (goals)."""

    name = "appraisals.goals"
    mode = Mode.ALL

    def goals_of(self, place: UUID, person: UUID, start: date, end: date) -> list[dict[str, Any]]:
        return []


def store() -> Store:
    return registry.one("appraisals.store")


def manager_of(place: UUID, person: UUID) -> UUID | None:
    for source in registry.active("appraisals.people"):
        found = source.approver_of(place, person)
        if found is not None and found != person:
            return found
    return None


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("appraisals.people"):
        out.extend(p for p in source.team_of(place, manager) if p not in out and p != manager)
    return out


def everyone(place: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("appraisals.people"):
        out.extend(p for p in source.everyone(place) if p not in out)
    return out


def goals_of(place: UUID, person: UUID, start: date, end: date) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for source in registry.active("appraisals.goals"):
        out.extend(source.goals_of(place, person, start, end))
    return out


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
