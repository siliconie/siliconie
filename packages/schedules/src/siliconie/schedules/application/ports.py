"""Schedules' ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain.errors import Rejected
from ..domain.repositories import Departures, Holds, Timetables


@contract
class Store(Contract):
    """Where schedules keeps its records. Infrastructure brings the Django store."""

    name = "schedules.store"
    mode = Mode.ONE

    timetables: Timetables
    departures: Departures
    holds: Holds


def store() -> Store:
    return registry.one("schedules.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
