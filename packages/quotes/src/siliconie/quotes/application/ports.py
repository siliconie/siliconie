"""Quotes' ports: its store and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Asks, Quotes


@contract
class Store(Contract):
    """Where quotes keeps its records. Infrastructure brings the Django store."""

    name = "quotes.store"
    mode = Mode.ONE

    asks: Asks
    quotes: Quotes


def store() -> Store:
    return registry.one("quotes.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(ctx: Any) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("quotes.time_zone") or "Africa/Dar_es_Salaam"))


def today(ctx: Any) -> date:
    return now().astimezone(zone(ctx)).date()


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
