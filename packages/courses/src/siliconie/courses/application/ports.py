"""Courses' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Courses, Done, Learners, Lessons, Units


@contract
class Store(Contract):
    """Where courses keeps its records. Infrastructure brings the Django store."""

    name = "courses.store"
    mode = Mode.ONE

    courses: Courses
    units: Units
    lessons: Lessons
    learners: Learners
    done: Done


@contract
class Quizzes(Contract):
    """Where quizzes is installed, how courses sees a quiz and how a person did at it."""

    name = "courses.quizzes"
    mode = Mode.ALL

    def quiz(self, key: UUID) -> dict[str, Any] | None:
        return None

    def best(self, key: UUID, person: UUID) -> dict[str, Any] | None:
        return None


def quizzes() -> Quizzes | None:
    found = list(registry.active("courses.quizzes"))
    return found[0] if found else None


def store() -> Store:
    return registry.one("courses.store")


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
        if exc.code.startswith("not_your_"):
            raise Forbidden(code=exc.code) from None
        raise Conflict(code=exc.code) from None
