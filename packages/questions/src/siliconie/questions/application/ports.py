"""Questions' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Pools, Questions


@contract
class Store(Contract):
    """Where questions keeps its records. Infrastructure brings the Django store."""

    name = "questions.store"
    mode = Mode.ONE

    questions: Questions
    pools: Pools


@contract
class Uses(Contract):
    """Packages built on questions (quizzes, games) say which questions and pools they still use, so those are
    archived rather than removed."""

    name = "questions.uses"
    mode = Mode.ALL

    def question_used(self, question: UUID) -> bool:
        return False

    def pool_used(self, pool: UUID) -> bool:
        return False


def store() -> Store:
    return registry.one("questions.store")


def used(kind: str, key: UUID) -> bool:
    return any(getattr(source, f"{kind}_used")(key) for source in registry.active("questions.uses"))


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
