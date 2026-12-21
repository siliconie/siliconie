"""Pos's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import People, Sales


@contract
class Store(Contract):
    """Where pos keeps its records. Infrastructure brings the Django store."""

    name = "pos.store"
    mode = Mode.ONE

    sales: Sales
    people: People


def store() -> Store:
    return registry.one("pos.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


TIME_ZONE = "pos.time_zone"


def zone(ctx: Context) -> ZoneInfo:
    """The place's time zone (``pos.time_zone``): which day a sale falls on."""
    try:
        return ZoneInfo(str(ctx.settings(TIME_ZONE) or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def today(ctx: Context) -> date:
    return now().astimezone(zone(ctx)).date()


def person_of(ctx: Context) -> UUID | None:
    return ctx.actor.id if ctx.actor.is_a("person") else None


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
