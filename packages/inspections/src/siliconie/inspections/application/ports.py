"""Inspections' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Actions, Checklists, Counters, Inspections


@contract
class Store(Contract):
    """Where inspections keeps its records. Infrastructure brings the Django store."""

    name = "inspections.store"
    mode = Mode.ONE

    checklists: Checklists
    inspections: Inspections
    actions: Actions
    counters: Counters


def store() -> Store:
    return registry.one("inspections.store")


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
        if exc.code.startswith("not_your_"):
            raise Forbidden(code=exc.code) from None
        raise Conflict(code=exc.code) from None


@contract
class Members(Contract):
    """Who belongs to the place. Infrastructure asks the container package."""

    name = "inspections.members"
    mode = Mode.ONE

    def in_place(self, place: UUID, person: UUID) -> bool:
        raise NotImplementedError


def members() -> Members:
    return registry.one("inspections.members")


def zone(ctx: Any) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("inspections.time_zone") or "Africa/Dar_es_Salaam"))


def local_today(ctx: Any) -> date:
    return now().astimezone(zone(ctx)).date()
