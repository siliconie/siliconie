"""Form's ports: the storage contract, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry

from ..domain.errors import Blocked, Rejected
from ..domain.repositories import Forms, Responses, Versions


@contract
class Store(Contract):
    """Where forms keep their records."""

    name = "form.store"
    mode = Mode.ONE

    forms: Forms
    versions: Versions
    responses: Responses


def store() -> Store:
    return registry.one("form.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields=exc.fields) from None
    except Blocked as exc:
        raise Conflict(exc.message or None, code=exc.code) from None
