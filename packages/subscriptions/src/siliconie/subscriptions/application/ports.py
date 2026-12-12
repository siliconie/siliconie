"""Subscriptions' ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import (Actions, Categories, Checkouts, Codes, Credit, Parameters, Plans, Redemptions,
                                   Subscriptions, Usages)


@contract
class Store(Contract):
    name = "subscriptions.store"
    mode = Mode.ONE

    categories: Categories
    plans: Plans
    parameters: Parameters
    subscriptions: Subscriptions
    usages: Usages
    credit: Credit
    checkouts: Checkouts
    actions: Actions
    codes: Codes
    redemptions: Redemptions


def store() -> Store:
    return registry.one("subscriptions.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
