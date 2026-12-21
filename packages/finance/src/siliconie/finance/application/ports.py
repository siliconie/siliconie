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


@contract
class Purpose(Contract):
    """Where payments of a package's own ``purpose`` are booked, when it is not a matter of taste. Paying back a debt,
    say, lowers what is owed to the place; booked as sales, the sale would count twice. It goes before what a place
    chooses in ``finance.purpose_accounts``, and holds for refunds of such payments too."""

    name = "finance.purpose"
    mode = Mode.ALL
    purpose: str = ""
    role: str = ""  # an account finance keeps, such as "receivables"


def fixed_role(purpose: str) -> str:
    """The role a package fixed for the purpose, or empty."""
    return next((p.role for p in registry.active("finance.purpose") if purpose and p.purpose == purpose), "")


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
