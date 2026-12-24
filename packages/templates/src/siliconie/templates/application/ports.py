"""Templates' ports: its store, the kinds of thing packages let people make from templates, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Mades, Templates, Versions


@contract
class Store(Contract):
    """Where templates keeps its records. Infrastructure brings the Django store."""

    name = "templates.store"
    mode = Mode.ONE

    templates: Templates
    versions: Versions
    made: Mades


@contract
class Kind(Contract):
    """A kind of thing people can make from a template, plugged in by the package that keeps such things. A
    template's payload is whatever the kind says it is: plain data (JSON), never files."""

    name = "templates.kind"
    mode = Mode.ALL
    key: str = ""  # such as "pages.site"
    label: Any = ""
    permission: str = ""  # what someone needs in a place to make one there

    def check(self, payload: dict[str, Any]) -> dict[str, Any]:
        """The payload as it is to be kept. Raise ``Rejected(field, code)`` when it won't do."""
        return payload

    def capture(self, ctx: Any, thing_id: str) -> dict[str, Any]:
        """A payload from something of this place, to start a template from. Raise ``Refused`` if it can't."""
        raise Refused("kind_cannot_capture")

    def make(self, ctx: Any, payload: dict[str, Any], name: str) -> dict[str, Any]:
        """Make a thing in ctx's place from a payload: ``{"id", "label"}``."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("templates.store")


def kind(key: str) -> Kind | None:
    for found in registry.active("templates.kind"):
        if found.key == key:
            return found
    return None


def kinds() -> list[Kind]:
    return list(registry.active("templates.kind"))


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, field: str) -> UUID | None:
    if value in (None, ""):
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Rejected(field, "invalid") from None


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_") or exc.code == "unknown_template":
            raise NotFound(code=exc.code) from None
        raise Conflict(code=exc.code) from None
