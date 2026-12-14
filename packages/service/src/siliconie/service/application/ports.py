"""Service's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Contract, Invalid, Mode, contract, registry
from siliconie.kernel.vault import digest as _digest

from ..domain.errors import Rejected
from ..domain.repositories import Accounts, Keys

# Keys were made while service accounts lived in identity; the digest keeps that purpose so they still work.
KEY_DIGEST = "identity.api_key"


@contract
class Store(Contract):
    """Where service keeps its records. Infrastructure brings the Django store."""

    name = "service.store"
    mode = Mode.ONE

    accounts: Accounts
    keys: Keys


def store() -> Store:
    return registry.one("service.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def digest(key: str) -> str:
    """A keyed digest of an API key: what is kept and looked up, never the key."""
    return _digest(KEY_DIGEST, key)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
