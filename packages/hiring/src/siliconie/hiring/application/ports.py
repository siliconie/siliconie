"""Hiring's ports: its store, scorecards, positions, taking people on, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Applications, Candidates, Interviews, Offers, Openings


@contract
class Store(Contract):
    """Where hiring keeps its records. Infrastructure brings the Django store."""

    name = "hiring.store"
    mode = Mode.ONE

    openings: Openings
    candidates: Candidates
    applications: Applications
    interviews: Interviews
    offers: Offers


@contract
class Scorecards(Contract):
    """An interview's scorecard, scored by its interviewers, from a package that scores (scoring)."""

    name = "hiring.scorecards"
    mode = Mode.ALL

    def start(self, ctx: Any, interview: UUID, title: str, label: str, criteria: list[dict[str, Any]],
              interviewers: list[UUID]) -> UUID | None:
        return None

    def finish(self, ctx: Any, sheet: UUID) -> Decimal | None:
        """Close it; the candidate's score, or None if it could not be scored."""
        return None

    def drop(self, ctx: Any, sheet: UUID, reason: str) -> None:
        return None

    def check(self, criteria: Any) -> list[dict[str, Any]]:
        return list(criteria or [])


@contract
class Positions(Contract):
    """The positions a place hires for, from a package that keeps them (positions)."""

    name = "hiring.positions"
    mode = Mode.ALL

    def title_of(self, place: UUID, position: UUID) -> str | None:
        """The position's title, or None if it is not one of this place's."""
        return None


@contract
class Hirer(Contract):
    """Taking someone on once hired, from a package that keeps staff (employment)."""

    name = "hiring.hirer"
    mode = Mode.ALL

    def hire(self, ctx: Any, person: UUID, position: UUID | None, start_on: date | None) -> bool:
        """Whether they were taken on."""
        return False


def store() -> Store:
    return registry.one("hiring.store")


def scorecards() -> Scorecards | None:
    return next(iter(registry.active("hiring.scorecards")), None)


def position_title(place: UUID, position: UUID) -> str | None:
    for source in registry.active("hiring.positions"):
        found = source.title_of(place, position)
        if found is not None:
            return found
    return None


def hirers() -> list[Hirer]:
    return list(registry.active("hiring.hirer"))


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
