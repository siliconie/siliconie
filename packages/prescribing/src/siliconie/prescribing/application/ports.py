"""Prescribing' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Prescriptions


@contract
class Store(Contract):
    """Where prescribing keeps its records. Infrastructure brings the Django store."""

    name = "prescribing.store"
    mode = Mode.ONE

    prescriptions: Prescriptions


def store() -> Store:
    return registry.one("prescribing.store")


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
class Health(Contract):
    """The place's patients and visits. Infrastructure asks the patients and visits packages."""

    name = "prescribing.health"
    mode = Mode.ONE

    def visit(self, place: UUID, visit: UUID) -> dict[str, Any] | None:
        raise NotImplementedError

    def allergies(self, place: UUID, patient: UUID) -> list[dict]:
        raise NotImplementedError

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        raise NotImplementedError

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        raise NotImplementedError


def health() -> Health:
    return registry.one("prescribing.health")


@contract
class Stock(Contract):
    """Where the pharmacy's stock is kept, when it is: inventory brings one. Without it nothing is counted."""

    name = "prescribing.stock"
    mode = Mode.ALL

    def take(self, ctx: Any, reference: str, lines: list[dict]) -> None:
        """Take ``lines`` ({"variant", "quantity"}) out of stock, once per reference."""
        raise NotImplementedError


def stock() -> Stock | None:
    found = registry.active("prescribing.stock")
    return found[0] if found else None
