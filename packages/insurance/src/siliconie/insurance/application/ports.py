"""Insurance' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Bills, Claims, Covers, Schemes


@contract
class Store(Contract):
    """Where insurance keeps its records. Infrastructure brings the Django store."""

    name = "insurance.store"
    mode = Mode.ONE

    schemes: Schemes
    covers: Covers
    claims: Claims
    bills: Bills


def store() -> Store:
    return registry.one("insurance.store")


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

    name = "insurance.health"
    mode = Mode.ONE

    def patient(self, place: UUID, patient: UUID) -> dict[str, Any] | None:
        """The patient's details ({"name", "person", ...}), or None when they aren't this place's."""
        raise NotImplementedError

    def visit(self, place: UUID, visit: UUID) -> dict[str, Any] | None:
        raise NotImplementedError

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        raise NotImplementedError

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        raise NotImplementedError


def health() -> Health:
    return registry.one("insurance.health")


@contract
class Billing(Contract):
    """Invoicing the patient's share, where billing is installed. Without it the share is only recorded."""

    name = "insurance.billing"
    mode = Mode.ALL

    def bill(self, ctx: Any, given: dict[str, Any]) -> dict[str, Any]:
        """Issue an invoice in the place: answers {"id", "token"}."""
        raise NotImplementedError


def billing() -> Billing | None:
    found = registry.active("insurance.billing")
    return found[0] if found else None
