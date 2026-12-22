"""Training's ports: its store, who manages whom, certificates, skills, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Courses, Enrolments, Sessions


@contract
class Store(Contract):
    """Where training keeps its records. Infrastructure brings the Django store."""

    name = "training.store"
    mode = Mode.ONE

    courses: Courses
    sessions: Sessions
    enrolments: Enrolments


@contract
class People(Contract):
    """Who manages whom, from a package that keeps staff (employment)."""

    name = "training.people"
    mode = Mode.ALL

    def manager_of(self, place: UUID, person: UUID) -> UUID | None:
        return None

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return []


@contract
class Certificates(Contract):
    """A certificate kept for someone who passed, from a package that keeps them (credentials)."""

    name = "training.certificates"
    mode = Mode.ALL

    def issue(self, ctx: Any, person: UUID, given: dict[str, Any], kind: Any) -> UUID | None:
        return None


@contract
class Skills(Contract):
    """Skills held once a course is passed, from a package that keeps them (skills)."""

    name = "training.skills"
    mode = Mode.ALL

    def hold(self, ctx: Any, person: UUID, skill: Any, level: int, evidence: str) -> None:
        return None

    def check(self, ctx: Any, skill: Any) -> bool:
        """Whether the place has such a skill."""
        return True


def store() -> Store:
    return registry.one("training.store")


def manager_of(place: UUID, person: UUID) -> UUID | None:
    for source in registry.active("training.people"):
        found = source.manager_of(place, person)
        if found is not None:
            return found
    return None


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("training.people"):
        out += [p for p in source.team_of(place, manager) if p not in out]
    return out


def certificates() -> list[Certificates]:
    return list(registry.active("training.certificates"))


def skill_sources() -> list[Skills]:
    return list(registry.active("training.skills"))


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
