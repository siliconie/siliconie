"""Cash count's ports: its store, the places sheets post to, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Lines, Sheets, Signoffs


@contract
class Store(Contract):
    """Where cash counts keep their records. Infrastructure brings the Django store."""

    name = "cashcount.store"
    mode = Mode.ONE

    sheets: Sheets
    lines: Lines
    signoffs: Signoffs


@contract
class Destination(Contract):
    """Where a line of a sheet can post, plugged in by the package that keeps such things (giving: a gift to a
    fund). ``post`` runs when a sheet is signed off, in the same transaction: refusing stops the sign-off.
    ``unpost`` runs when a signed-off sheet is voided."""

    name = "cashcount.destination"
    mode = Mode.ALL
    key: str = ""  # such as giving.fund
    label: Any = ""

    def options(self, ctx: Any) -> list[dict[str, Any]]:
        """What a line can go to in the place: [{"id", "name"}]."""
        return []

    def post(self, ctx: Any, sheet: dict[str, Any], lines: list[dict[str, Any]]) -> None:
        raise NotImplementedError

    def unpost(self, ctx: Any, sheet: dict[str, Any]) -> None:
        return None


def store() -> Store:
    return registry.one("cashcount.store")


def destination(key: str) -> Destination | None:
    for found in registry.active("cashcount.destination"):
        if found.key == key:
            return found
    return None


def destinations() -> list[Destination]:
    return list(registry.active("cashcount.destination"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def today(ctx: Any) -> date:
    return now().astimezone(ZoneInfo(str(ctx.settings("cashcount.time_zone") or "Africa/Dar_es_Salaam"))).date()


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
