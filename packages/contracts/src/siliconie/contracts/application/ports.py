"""Contracts' ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, time, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry
from siliconie.kernel.isolation import system_context

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Certificates, Changes, Contracts, Payments

CONTRACT, CHANGE, CERTIFICATE = "contracts.contract", "contracts.change", "contracts.certificate"  # as others know them


@contract
class Store(Contract):
    """Where contracts keeps its records. Infrastructure brings the Django store."""

    name = "contracts.store"
    mode = Mode.ONE

    contracts: Contracts
    changes: Changes
    certificates: Certificates
    payments: Payments


def store() -> Store:
    return registry.one("contracts.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(place: UUID) -> ZoneInfo:
    """The time zone of who has the work done: days are counted there."""
    with system_context(place) as there:
        try:
            return ZoneInfo(str(there.settings("contracts.time_zone") or "UTC"))
        except (ZoneInfoNotFoundError, ValueError):
            return ZoneInfo("UTC")


def today(place: UUID) -> date:
    return day_of(place, now())


def day_of(place: UUID, at: datetime) -> date:
    return at.astimezone(zone(place)).date()


def morning(place: UUID, on: date) -> datetime:
    return datetime.combine(on, time(8), zone(place))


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
