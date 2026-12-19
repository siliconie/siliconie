"""Boq's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry
from siliconie.kernel.errors import message_text

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Bills, Lines, Measurements, Offers, Versions

SHOWN = 20  # line numbers named in an error


@contract
class Store(Contract):
    """Where boq keeps its records. Infrastructure brings the Django store."""

    name = "boq.store"
    mode = Mode.ONE

    bills: Bills
    lines: Lines
    versions: Versions
    offers: Offers
    measurements: Measurements


def store() -> Store:
    return registry.one("boq.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, missing: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused(missing) from None


class _Named:
    """An error's text with the lines in the way, put together when it is written out, in the reader's language."""

    def __init__(self, code: str, lines: list[str]) -> None:
        self.code, self.lines = code, lines

    def __str__(self) -> str:
        more = "…" if len(self.lines) > SHOWN else ""
        return f"{message_text(self.code)} {', '.join(self.lines[:SHOWN])}{more}"


@contextmanager
def refusals() -> Iterator[None]:
    """The domain's refusals as the kernel's errors; lines in the way are named in the text."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        raise Conflict(_Named(exc.code, exc.lines) if exc.lines else None, code=exc.code) from None
