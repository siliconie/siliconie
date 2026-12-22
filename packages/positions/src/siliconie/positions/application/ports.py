"""Positions' ports: its store, who holds a position (another package's), and helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Jobs, Paths, Positions, Successors


@contract
class Store(Contract):
    """Where positions keeps its records. Infrastructure brings the Django store."""

    name = "positions.store"
    mode = Mode.ONE

    jobs: Jobs
    positions: Positions
    paths: Paths
    successors: Successors


@contract
class Holders(Contract):
    """Who holds positions, from a package that keeps that, such as employment. With none installed, nobody holds
    any and every seat is vacant."""

    name = "positions.holders"
    mode = Mode.ALL

    def holders(self, position_ids: list[UUID]) -> dict[UUID, list[UUID]]:
        """The people holding each position now."""
        return {}


def store() -> Store:
    return registry.one("positions.store")


def holders(position_ids: list[UUID]) -> dict[UUID, list[UUID]]:
    out: dict[UUID, list[UUID]] = {p: [] for p in position_ids}
    for source in registry.active("positions.holders"):
        for position, people in (source.holders(position_ids) or {}).items():
            out.setdefault(position, []).extend(p for p in people if p not in out.get(position, []))
    return out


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
