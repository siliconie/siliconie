"""Trades' ports: its store, where traded goods come from, and helpers."""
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
from ..domain.repositories import Trades


@contract
class Store(Contract):
    """Where trades keeps its records. Infrastructure brings the Django store."""

    name = "trades.store"
    mode = Mode.ONE

    trades: Trades


@contract
class Goods(Contract):
    """Where traded goods are held, plugged in by the package that keeps them (lots)."""

    name = "trades.goods"
    mode = Mode.ALL
    key: str = ""

    def describe(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        """{"label", "quantity", "unit", "active"}, or None if the place has no such thing."""
        raise NotImplementedError

    def dispatched(self, ctx: Any, key: UUID, quantity: Decimal, reference: str, details: dict[str, str]) -> None:
        """The goods left: take them out (refusing stops the dispatch)."""
        raise NotImplementedError


@contract
class Offers(Contract):
    """Accepted offers a trade can carry on, plugged in by the package that keeps them (quotes)."""

    name = "trades.offers"
    mode = Mode.ALL
    key: str = ""

    def describe(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        """{"number", "person", "title", "status", "lines", "currency", "total", "deposit", "deposit_percent",
        "terms", "deposit_invoice", "deposit_token", "balance_invoice", "balance_token"}, or None."""
        raise NotImplementedError


def offers() -> Offers | None:
    for found in registry.active("trades.offers"):
        if found.key == "quotes.quote":
            return found
    return None


def store() -> Store:
    return registry.one("trades.store")


def goods() -> Goods | None:
    for found in registry.active("trades.goods"):
        if found.key == "lots.lot":
            return found
    return None


def now() -> datetime:
    return datetime.now(timezone.utc)


def today(ctx: Any) -> date:
    return now().astimezone(ZoneInfo(str(ctx.settings("trades.time_zone") or "Africa/Dar_es_Salaam"))).date()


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
