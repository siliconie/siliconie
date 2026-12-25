"""Assays' ports: its store, the things an assay can be about, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Assays


@contract
class Store(Contract):
    """Where assays keeps its records. Infrastructure brings the Django store."""

    name = "assays.store"
    mode = Mode.ONE

    assays: Assays


@contract
class Subject(Contract):
    """Something an assay can be about, plugged in by the package that keeps it (lots: a lot)."""

    name = "assays.subject"
    mode = Mode.ALL
    key: str = ""  # such as lots.lot
    label: Any = ""

    def describe(self, place: UUID, key: UUID) -> str | None:
        """What it's called, if the place has it; None if not."""
        raise NotImplementedError

    def recorded(self, ctx: Any, key: UUID, assay: dict[str, Any]) -> None:
        """An assay about it was recorded (lots adds it to the lot's history)."""
        return None


def store() -> Store:
    return registry.one("assays.store")


def subject(key: str) -> Subject | None:
    for found in registry.active("assays.subject"):
        if found.key == key:
            return found
    return None


def subjects() -> list[Subject]:
    return list(registry.active("assays.subject"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, field: str) -> UUID | None:
    if value in (None, ""):
        return None
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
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
