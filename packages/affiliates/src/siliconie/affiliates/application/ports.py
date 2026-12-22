"""Affiliates' ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotEntitled, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Affiliates, Commissions, Payouts, Programs, Referrals


@contract
class Store(Contract):
    """Where affiliates keeps its records. Infrastructure brings the Django store."""

    name = "affiliates.store"
    mode = Mode.ONE

    programs: Programs
    affiliates: Affiliates
    referrals: Referrals
    commissions: Commissions
    payouts: Payouts


@contract
class Wallets(Contract):
    """Pays commissions into affiliates' wallets, where a package that keeps wallets is installed. Raises the kernel's
    errors when it cannot, such as Conflict (``wallet_not_ready``) or Invalid (``insufficient_balance``), having
    changed nothing."""

    name = "affiliates.wallets"
    mode = Mode.ALL

    def pay(self, ctx: Context, person: UUID, currency: str, amount: Any, tag: str, description: str, *,
            from_fees: bool) -> None:
        raise NotImplementedError


def store() -> Store:
    return registry.one("affiliates.store")


def wallets() -> list[Wallets]:
    return list(registry.active("affiliates.wallets"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def require_entitled(there: Context, operation: str = "affiliates") -> None:
    if not all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements")):
        raise NotEntitled()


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
