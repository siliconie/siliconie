"""Wallet's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Movements, People, TopUps, Wallets, Withdrawals


@contract
class Store(Contract):
    """Where wallet keeps its records. Infrastructure brings the Django store."""

    name = "wallet.store"
    mode = Mode.ONE

    wallets: Wallets
    movements: Movements
    topups: TopUps
    withdrawals: Withdrawals
    people: People


def store() -> Store:
    return registry.one("wallet.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def person_of(ctx: Context) -> UUID | None:
    return ctx.actor.id if ctx.actor.is_a("person") else None


def as_uuid(value: Any, missing: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused(missing) from None


def entitled(there: Context, operation: str) -> bool:
    """Whether the place may still use wallet, as its licence says."""
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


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
