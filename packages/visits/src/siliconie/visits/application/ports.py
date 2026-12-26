"""Visits' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Visits


@contract
class Store(Contract):
    """Where visits keeps its records. Infrastructure brings the Django store."""

    name = "visits.store"
    mode = Mode.ONE

    visits: Visits


def store() -> Store:
    return registry.one("visits.store")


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
class Patients(Contract):
    """The patients this place has. Infrastructure asks the patients package."""

    name = "visits.patients"
    mode = Mode.ONE

    def exists(self, place: UUID, patient: UUID) -> bool:
        raise NotImplementedError

    def person_of(self, place: UUID, patient: UUID) -> UUID | None:
        raise NotImplementedError

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        raise NotImplementedError

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        raise NotImplementedError


def patients() -> Patients:
    return registry.one("visits.patients")


@contract
class Bookings(Contract):
    """Appointments, where bookings is installed: a visit can start from one, and the booking is then done."""

    name = "visits.bookings"
    mode = Mode.ALL

    def booking(self, place: UUID, booking: UUID) -> dict | None:
        """{"id", "status", "person", "name", "starts_at", "service"}, or None if the place has no such booking."""
        raise NotImplementedError

    def arrive(self, ctx: Any, booking: UUID) -> None:
        raise NotImplementedError


def bookings() -> Bookings | None:
    found = registry.active("visits.bookings")
    return found[0] if found else None
