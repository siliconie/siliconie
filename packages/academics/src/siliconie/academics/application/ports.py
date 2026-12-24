"""Academics' ports: its store, what other packages say they still use, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Classes, Entries, Periods, Programmes, Subjects, Teachings


@contract
class Store(Contract):
    """Where academics keeps its records. Infrastructure brings the Django store."""

    name = "academics.store"
    mode = Mode.ONE

    periods: Periods
    programmes: Programmes
    subjects: Subjects
    entries: Entries
    classes: Classes
    teachings: Teachings


@contract
class Uses(Contract):
    """Packages built on academics (enrolment, registers, gradebook) say what they still hold, so a year, class or
    subject with students, registers or marks is not removed from under them."""

    name = "academics.uses"
    mode = Mode.ALL

    def period_used(self, period: UUID) -> bool:
        return False

    def class_used(self, class_id: UUID) -> bool:
        return False

    def subject_used(self, subject: UUID) -> bool:
        return False


def store() -> Store:
    return registry.one("academics.store")


def used(kind: str, key: UUID) -> bool:
    return any(getattr(source, f"{kind}_used")(key) for source in registry.active("academics.uses"))


def now() -> datetime:
    return datetime.now(timezone.utc)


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
        raise Conflict(code=exc.code) from None
