"""Remittances' ports: its store, the bases rules read income from, the place tree, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Remittances, Rules


@contract
class Store(Contract):
    """Where remittances keep their records. Infrastructure brings the Django store."""

    name = "remittances.store"
    mode = Mode.ONE

    rules: Rules
    remittances: Remittances


@contract
class Basis(Contract):
    """What a rule can read a place's income from, plugged in by the package that keeps it (giving: gifts to funds
    of a category). ``income`` runs in the sending place."""

    name = "remittances.basis"
    mode = Mode.ALL
    key: str = ""  # such as giving.category
    label: Any = ""

    def values(self) -> list[dict[str, Any]]:
        """What a rule can choose: [{"value", "name"}]."""
        return []

    def income(self, ctx: Any, value: str, start: date, end: date) -> Decimal:
        raise NotImplementedError


@contract
class Places(Contract):
    """The place tree. Infrastructure asks the container package."""

    name = "remittances.places"
    mode = Mode.ONE

    def ancestors(self, place: UUID) -> list[UUID]:
        """The places above, nearest first."""
        raise NotImplementedError

    def names(self, ids: list[UUID]) -> dict[UUID, str]:
        raise NotImplementedError


def store() -> Store:
    return registry.one("remittances.store")


def places() -> Places:
    return registry.one("remittances.places")


def basis(key: str) -> Basis | None:
    for found in registry.active("remittances.basis"):
        if found.key == key:
            return found
    return None


def bases() -> list[Basis]:
    return list(registry.active("remittances.basis"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def today(ctx: Any) -> date:
    return now().astimezone(ZoneInfo(str(ctx.settings("remittances.time_zone") or "Africa/Dar_es_Salaam"))).date()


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
