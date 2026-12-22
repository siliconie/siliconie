"""Pipelines' ports: its store, the subjects other packages plug in, and helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Cards, Moves, Pipelines, Stages


@contract
class Store(Contract):
    """Where pipelines keeps its records. Infrastructure brings the Django store."""

    name = "pipelines.store"
    mode = Mode.ONE

    pipelines: Pipelines
    stages: Stages
    cards: Cards
    moves: Moves


@contract
class Subject(Contract):
    """Something another package keeps that cards can be about, such as a contact or a candidate: the package plugs
    one in for its ``type``. ``ctx`` is the asking person's, in the place the card is kept."""

    name = "pipelines.subject"
    mode = Mode.ALL
    type: str = ""

    def place(self, ctx: Any, subject_id: str) -> UUID | None:
        """The place that keeps it, or None when there is no such record."""
        raise NotImplementedError

    def title(self, ctx: Any, subject_id: str) -> str:
        return ""

    def link(self, ctx: Any, subject_id: str) -> str:
        """Where it is seen."""
        return ""


def store() -> Store:
    return registry.one("pipelines.store")


def subject_of(subject_type: str) -> Subject:
    found = types.serving("pipelines.subject", subject_type)
    if found is None:
        raise Rejected("subject_type", "unknown_subject_type")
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
