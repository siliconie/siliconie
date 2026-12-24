"""Fundraising's ports: its store, how gifts are paid, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Campaigns, Gifts, Milestones, Updates


@contract
class Store(Contract):
    """Where fundraising keeps its records. Infrastructure brings the Django store."""

    name = "fundraising.store"
    mode = Mode.ONE

    campaigns: Campaigns
    gifts: Gifts
    updates: Updates
    milestones: Milestones


@contract
class Checkout(Contract):
    """Taking gifts online, from a package that can (payments). Without one, staff record gifts by hand.
    ``start`` answers the payment's id, status and, for a card, the page to pay on; when it settles, the checkout
    calls ``giving.received`` or ``giving.failed``."""

    name = "fundraising.checkout"
    mode = Mode.ONE

    def start(self, ctx: Any, amount: Decimal, currency: str, account: str, *, reference: str, description: str,
              method: str, network: str, person: UUID | None, payer: dict[str, str] | None,
              return_url: str) -> dict[str, Any]:
        raise NotImplementedError

    def refund(self, ctx: Any, payment_id: UUID) -> bool:
        return False


def store() -> Store:
    return registry.one("fundraising.store")


def checkout() -> Checkout | None:
    found = registry.active("fundraising.checkout")
    return found[0] if found else None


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
