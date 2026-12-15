"""Warehouse ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain.errors import Rejected
from ..domain.repositories import Locations, Lots, Movements, Releases

LOT, RELEASE = "warehouse.lot", "warehouse.release"


@contract
class Store(Contract):
    """Where the warehouse keeps its records. Infrastructure brings the Django store."""

    name = "warehouse.store"
    mode = Mode.ONE

    locations: Locations
    lots: Lots
    movements: Movements
    releases: Releases


def store() -> Store:
    return registry.one("warehouse.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
