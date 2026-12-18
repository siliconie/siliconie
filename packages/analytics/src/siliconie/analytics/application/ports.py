"""Analytics' ports: its store, the platform's secret for pseudonymous keys, and small shared helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry

from ..domain import repositories as r
from ..domain.errors import Refused, Rejected


@contract
class Store(Contract):
    """Where analytics keeps its records. Infrastructure brings the Django store."""

    name = "analytics.store"
    mode = Mode.ONE

    events: r.Events
    sessions: r.Sessions
    links: r.Links
    consents: r.Consents
    batches: r.Batches
    item_days: r.ItemDays
    search_days: r.SearchDays
    pairs: r.Pairs
    experiments: r.Experiments

    def secret(self) -> bytes:
        """The platform's secret, from which pseudonymous keys are made."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("analytics.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
