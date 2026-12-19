"""Scoring's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Entries, Scorers, Sheets


@contract
class Store(Contract):
    """Where scoring keeps its records. Infrastructure brings the Django store."""

    name = "scoring.store"
    mode = Mode.ONE

    sheets: Sheets
    entries: Entries
    scorers: Scorers


def store() -> Store:
    return registry.one("scoring.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, missing: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused(missing) from None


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
