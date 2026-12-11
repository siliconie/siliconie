"""Finance's ports: the record store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain.errors import Rejected
from ..domain.repositories import Accounts, Books, Entries, Requests


@contract
class Store(Contract):
    """Where finance keeps its books."""

    name = "finance.store"
    mode = Mode.ONE

    books: Books
    accounts: Accounts
    entries: Entries
    requests: Requests


def store() -> Store:
    return registry.one("finance.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
