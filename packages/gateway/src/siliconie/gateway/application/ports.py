"""The gateway's ports: its store, and the sender that POSTs callbacks."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain.errors import Rejected
from ..domain.repositories import Clients, Deliveries, Transactions


@contract
class Store(Contract):
    name = "gateway.store"
    mode = Mode.ONE

    clients: Clients
    transactions: Transactions
    deliveries: Deliveries


@dataclass
class Sent:
    status: int | None  # None: no answer at all
    error: str = ""


@contract
class Sender(Contract):
    """POSTs a callback and says how the client answered. It never raises."""

    name = "gateway.sender"
    mode = Mode.ONE

    def post(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> Sent:
        raise NotImplementedError


def store() -> Store:
    return registry.one("gateway.store")


def sender() -> Sender:
    return registry.one("gateway.sender")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
