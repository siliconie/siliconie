"""Inventory's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotEntitled, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import (Batches, Bookings, Categories, Deliverables, Fields, Grants, Inventories, Items,
                                   Keys, Movements, Prices, Reservations, Variants)


@contract
class Store(Contract):
    name = "inventory.store"
    mode = Mode.ONE

    inventories: Inventories
    categories: Categories
    fields: Fields
    items: Items
    variants: Variants
    prices: Prices
    movements: Movements
    batches: Batches
    reservations: Reservations
    bookings: Bookings
    deliverables: Deliverables
    keys: Keys
    grants: Grants


def store() -> Store:
    return registry.one("inventory.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def entitled(there: Context, operation: str) -> bool:
    """Whether the place may still use inventory, as its licence says."""
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


def require_entitled(there: Context, operation: str = "inventory") -> None:
    if not entitled(there, operation):
        raise NotEntitled()


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
