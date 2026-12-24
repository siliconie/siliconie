"""Leagues' ports: its store, taking entry fees, games, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Entries, Leagues, Matches


@contract
class Store(Contract):
    """Where leagues keeps its records. Infrastructure brings the Django store."""

    name = "leagues.store"
    mode = Mode.ONE

    leagues: Leagues
    entries: Entries
    matches: Matches


@contract
class Games(Contract):
    """Where games is installed, how leagues sees a game and a person's best score at it."""

    name = "leagues.games"
    mode = Mode.ALL

    def game(self, key: UUID) -> dict[str, Any] | None:
        return None

    def best(self, key: UUID, person: UUID, since: datetime | None, until: datetime | None
             ) -> dict[str, Any] | None:
        return None


def games() -> Games | None:
    found = list(registry.active("leagues.games"))
    return found[0] if found else None


@contract
class Checkout(Contract):
    """Taking entry fees, from a package that can (payments). Without one, only free leagues take entries.
    ``start`` answers the payment's id, status and, for a card, the page to pay on; when it settles, the checkout
    calls ``entering.paid`` or ``entering.unpaid``."""

    name = "leagues.checkout"
    mode = Mode.ONE

    def start(self, ctx: Any, amount: Decimal, currency: str, account: str, *, reference: str, description: str,
              method: str, network: str, person: UUID | None, payer: dict[str, str] | None,
              return_url: str) -> dict[str, Any]:
        raise NotImplementedError

    def refund(self, ctx: Any, payment_id: UUID) -> bool:
        return False


def checkout() -> Checkout | None:
    found = registry.active("leagues.checkout")
    return found[0] if found else None


def store() -> Store:
    return registry.one("leagues.store")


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
