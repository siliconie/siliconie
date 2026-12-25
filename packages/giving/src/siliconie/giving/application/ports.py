"""Giving's ports: its store, taking gifts online, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Counters, Funds, Gifts, Pledges, Statements


@contract
class Store(Contract):
    """Where giving keeps its records. Infrastructure brings the Django store."""

    name = "giving.store"
    mode = Mode.ONE

    funds: Funds
    gifts: Gifts
    pledges: Pledges
    statements: Statements
    counters: Counters


@contract
class Checkout(Contract):
    """Taking gifts online, from a package that can (payments). Without one, gifts are only recorded by hand.
    ``start`` answers the payment's id, status and, for a card, the page to pay on; when it settles, the checkout
    calls ``gifts.paid`` or ``gifts.unpaid``."""

    name = "giving.checkout"
    mode = Mode.ONE

    def start(self, ctx: Any, amount: Decimal, currency: str, account: str, *, reference: str, description: str,
              method: str, network: str, person: UUID | None, payer: dict[str, str] | None,
              return_url: str) -> dict[str, Any]:
        raise NotImplementedError

    def refund(self, ctx: Any, payment_id: UUID) -> bool:
        return False


def checkout() -> Checkout | None:
    found = registry.active("giving.checkout")
    return found[0] if found else None


def store() -> Store:
    return registry.one("giving.store")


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
        if exc.code.startswith("not_your_"):
            raise Forbidden(code=exc.code) from None
        raise Conflict(code=exc.code) from None


def today(ctx: Any) -> date:
    """Today in the place's time zone."""
    from zoneinfo import ZoneInfo

    return now().astimezone(ZoneInfo(str(ctx.settings("giving.time_zone") or "Africa/Dar_es_Salaam"))).date()
