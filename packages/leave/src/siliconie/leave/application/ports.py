"""Leave's ports: its store, who approves a person's leave, a place's own approval flow, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Balances, Holidays, Kinds, Requests


@contract
class Store(Contract):
    """Where leave keeps its records. Infrastructure brings the Django store."""

    name = "leave.store"
    mode = Mode.ONE

    kinds: Kinds
    balances: Balances
    holidays: Holidays
    requests: Requests


@contract
class Approver(Contract):
    """Who decides a person's leave in a place, such as their manager, from a package that knows (employment)."""

    name = "leave.approver"
    mode = Mode.ALL

    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return None

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        """The people this manager decides leave for."""
        return []


@contract
class Flow(Contract):
    """A place's own approval flow for leave, where approvals is installed and the place set one."""

    name = "leave.flow"
    mode = Mode.ALL

    def wanted(self, ctx: Any) -> bool:
        return False

    def ask(self, ctx: Any, request_id: UUID, note: str) -> str:
        """Ask; the request's status right after (``approved`` where no step was needed)."""
        return "pending"

    def drop(self, ctx: Any, request_id: UUID) -> None:
        return None


def store() -> Store:
    return registry.one("leave.store")


def approver_of(place: UUID, person: UUID) -> UUID | None:
    for source in registry.active("leave.approver"):
        found = source.approver_of(place, person)
        if found is not None and found != person:
            return found
    return None


def team_of(place: UUID, manager: UUID) -> list[UUID]:
    out: list[UUID] = []
    for source in registry.active("leave.approver"):
        out.extend(p for p in source.team_of(place, manager) if p not in out and p != manager)
    return out


def flow(ctx: Any) -> Flow | None:
    return next((f for f in registry.active("leave.flow") if f.wanted(ctx)), None)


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
        raise Conflict(code=exc.code) from None
