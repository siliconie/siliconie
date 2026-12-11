"""PayLink's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain.errors import Rejected
from ..domain.repositories import Links, Payments


@contract
class Store(Contract):
    name = "paylink.store"
    mode = Mode.ONE

    links: Links
    payments: Payments


def store() -> Store:
    return registry.one("paylink.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
