"""Ratings' ports: its store, the subjects other packages plug in, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Ratings

SUBJECT = "ratings.subject"


@contract
class Store(Contract):
    """Where ratings keeps its records. Infrastructure brings the Django store."""

    name = "ratings.store"
    mode = Mode.ONE

    ratings: Ratings


@dataclass(frozen=True)
class About:
    title: str


@contract
class Subject(Contract):
    """A kind of thing people can rate. The package that owns the type declares that it implements
    ``ratings.subject`` and plugs one of these in. ``ctx`` is in the place the thing belongs to."""

    name = SUBJECT
    mode = Mode.ALL

    type: str = ""
    label: Any = ""

    def describe(self, ctx: Any, subject_id: str) -> About | None:
        """The thing, or None when there is no such thing in ``ctx.container``."""
        raise NotImplementedError

    def may_rate(self, ctx: Any, subject_id: str, person: UUID) -> bool:
        """Whether this person may rate it, for example because they bought it. Anyone signed in, if not changed."""
        return True


def store() -> Store:
    return registry.one("ratings.store")


def subject_of(subject_type: Any) -> Subject:
    found = types.serving(SUBJECT, str(subject_type or ""))
    if found is None:
        raise Refused("no_such_rating_kind")
    return found


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, missing: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused(missing) from None


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        if exc.code == "may_not_rate":
            raise Forbidden(code=exc.code) from None
        raise Conflict(code=exc.code) from None
