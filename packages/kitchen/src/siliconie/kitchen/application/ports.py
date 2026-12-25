"""Kitchen's ports: its store, the recipes it sells, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Orders


@contract
class Store(Contract):
    """Where kitchen keeps its records. Infrastructure brings the Django store."""

    name = "kitchen.store"
    mode = Mode.ONE

    orders: Orders


@contract
class Dishes(Contract):
    """What can be ordered: infrastructure reads the recipes package."""

    name = "kitchen.dishes"
    mode = Mode.ONE

    def dish(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        """{"id", "name", "price", "portion_cost", "active"}, or None."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("kitchen.store")


def dishes() -> Dishes:
    return registry.one("kitchen.dishes")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(ctx: Any) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("kitchen.time_zone") or "Africa/Dar_es_Salaam"))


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
