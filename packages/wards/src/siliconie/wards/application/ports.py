"""Wards' ports: its store, the place's patients and visits, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Admissions, Beds, Rounds, Wards


@contract
class Store(Contract):
    """Where wards keeps its records. Infrastructure brings the Django store."""

    name = "wards.store"
    mode = Mode.ONE

    wards: Wards
    beds: Beds
    admissions: Admissions
    rounds: Rounds


def store() -> Store:
    return registry.one("wards.store")


@contract
class Health(Contract):
    """The place's patients and visits. Infrastructure asks the patients and visits packages."""

    name = "wards.health"
    mode = Mode.ONE

    def patient(self, place: UUID, patient: UUID) -> dict[str, Any] | None:
        raise NotImplementedError

    def visit(self, place: UUID, visit: UUID) -> dict[str, Any] | None:
        raise NotImplementedError

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        raise NotImplementedError

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        raise NotImplementedError


def health() -> Health:
    return registry.one("wards.health")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(ctx: Any) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("wards.time_zone") or "Africa/Dar_es_Salaam"))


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
