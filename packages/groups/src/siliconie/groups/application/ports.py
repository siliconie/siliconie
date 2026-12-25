"""Groups' ports: its store, the place's members, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Attendances, Groups, Meetings, Members


@contract
class Store(Contract):
    """Where groups keep their records. Infrastructure brings the Django store."""

    name = "groups.store"
    mode = Mode.ONE

    groups: Groups
    members: Members
    meetings: Meetings
    attendances: Attendances


@contract
class People(Contract):
    """Who belongs to the place. Infrastructure asks the container package."""

    name = "groups.people"
    mode = Mode.ONE

    def in_place(self, place: UUID, person: UUID) -> bool:
        raise NotImplementedError


def store() -> Store:
    return registry.one("groups.store")


def people() -> People:
    return registry.one("groups.people")


def now() -> datetime:
    return datetime.now(timezone.utc)


def today(ctx: Any) -> date:
    return now().astimezone(ZoneInfo(str(ctx.settings("groups.time_zone") or "Africa/Dar_es_Salaam"))).date()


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
