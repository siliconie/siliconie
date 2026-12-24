"""Tasks' ports: its store, the packages whose things tasks can be part of, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Entries, Links, Tasks


@contract
class Store(Contract):
    """Where tasks keeps its records. Infrastructure brings the Django store."""

    name = "tasks.store"
    mode = Mode.ONE

    tasks: Tasks
    links: Links
    entries: Entries


@contract
class Scope(Contract):
    """A package whose things hold tasks (projects for a project) says which kinds it keeps, which place keeps one,
    and who may see or change its tasks: its own members, beyond the place's staff."""

    name = "tasks.scope"
    mode = Mode.ALL
    kinds: tuple[str, ...] = ()

    def place_of(self, kind: str, thing: UUID) -> UUID | None:
        return None

    def may(self, kind: str, thing: UUID, person: UUID, write: bool) -> bool:
        return False

    def title(self, kind: str, thing: UUID) -> str:
        return ""

    def people(self, kind: str, thing: UUID) -> list[UUID]:
        """Who can be given its tasks."""
        return []


def store() -> Store:
    return registry.one("tasks.store")


def scope(kind: str) -> Scope | None:
    for found in registry.active("tasks.scope"):
        if kind in found.kinds:
            return found
    return None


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
