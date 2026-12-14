"""Actor's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Actors, Handles, Organisations


@contract
class Store(Contract):
    """Where actor keeps its records. Infrastructure brings the Django store."""

    name = "actor.store"
    mode = Mode.ONE

    actors: Actors
    handles: Handles
    organisations: Organisations

    def savepoint(self) -> AbstractContextManager[None]:
        """Undo what is written inside it, and only that, if it raises."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("actor.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
