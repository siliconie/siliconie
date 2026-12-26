"""Immunisations' ports: its store, the place's patients, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Doses, Enrolments, Vaccines


@contract
class Store(Contract):
    """Where immunisations keeps its records. Infrastructure brings the Django store."""

    name = "immunisations.store"
    mode = Mode.ONE

    vaccines: Vaccines
    enrolments: Enrolments
    doses: Doses


def store() -> Store:
    return registry.one("immunisations.store")


@contract
class Health(Contract):
    """The place's patients. Infrastructure asks the patients package."""

    name = "immunisations.health"
    mode = Mode.ONE

    def patient(self, place: UUID, patient: UUID) -> dict[str, Any] | None:
        raise NotImplementedError

    def person_of(self, place: UUID, patient: UUID) -> UUID | None:
        """The account a patient's record is linked to (a parent's, for a child), if any."""
        raise NotImplementedError

    def of_person(self, place: UUID, person: UUID) -> list[UUID]:
        raise NotImplementedError

    def looked(self, ctx: Any, patient: UUID, what: str, note: str) -> None:
        raise NotImplementedError


def health() -> Health:
    return registry.one("immunisations.health")


@contract
class Reminders(Contract):
    """Telling the person a record is linked to that a dose is due. Infrastructure brings notifications."""

    name = "immunisations.reminders"
    mode = Mode.ALL

    def remind(self, ctx: Any, person: UUID, patient_name: str, vaccine: str, dose: int) -> None:
        raise NotImplementedError


def reminders() -> list[Reminders]:
    return registry.active("immunisations.reminders")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(ctx: Any) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("immunisations.time_zone") or "Africa/Dar_es_Salaam"))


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
