"""Skills' ports: its store, the targets other packages plug in, and helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Holdings, Needs, Skills


@contract
class Store(Contract):
    """Where skills keeps its records. Infrastructure brings the Django store."""

    name = "skills.store"
    mode = Mode.ONE

    skills: Skills
    holdings: Holdings
    needs: Needs


@contract
class Target(Contract):
    """Something another package keeps that needs skills, such as a position, a job opening or a project: the
    package plugs one in for its ``type``. ``ctx`` is the asking person's."""

    name = "skills.target"
    mode = Mode.ALL
    type: str = ""

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        """The place that keeps it, or None when there is no such record."""
        raise NotImplementedError

    def title(self, ctx: Any, target_id: str) -> str:
        return ""

    def link(self, ctx: Any, target_id: str) -> str:
        """Where it is seen."""
        return ""


def store() -> Store:
    return registry.one("skills.store")


def target_of(target_type: str) -> Target:
    found = types.serving("skills.target", target_type)
    if found is None:
        raise Rejected("target_type", "unknown_target_type")
    return found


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
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        raise Conflict(code=exc.code) from None
