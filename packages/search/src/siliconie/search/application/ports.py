"""Search's ports: its store, the sources other packages plug in, and helpers."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Documents

SOURCE = "search.source"


@contract
class Store(Contract):
    """Where search keeps its index. Infrastructure brings the Django store."""

    name = "search.store"
    mode = Mode.ONE

    documents: Documents


@dataclass(frozen=True)
class Found:
    """One thing a source lists."""

    source_id: str
    title: str
    snippet: str = ""
    body: str = ""
    link: str = ""
    facts: dict[str, Any] = field(default_factory=dict)
    public: bool = False
    permission: str = ""  # the source's own if empty


@contract
class Source(Contract):
    """A kind of thing people can find. The package that owns the type declares that it implements
    ``search.source`` and plugs one of these in."""

    name = SOURCE
    mode = Mode.ALL

    type: str = ""
    label: Any = ""
    permission: str = ""  # needed to see these, unless a thing is public

    def everything(self, place: UUID) -> Iterable[Found]:
        """All of a place's things of this type, as they are now."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("search.store")


def sources() -> list[Source]:
    return [found for t in types.served(SOURCE) if (found := types.serving(SOURCE, t)) is not None]


def source_of(type_: str) -> Source | None:
    return types.serving(SOURCE, type_) if type_ else None


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        raise Conflict(code=exc.code) from None
