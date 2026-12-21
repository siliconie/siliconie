"""Sharing's ports: its store, and the things it shares, as other packages plug them in."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.errors import Refused, Rejected
from ..domain.repositories import People, Shares


@contract
class Store(Contract):
    """Where sharing keeps its records. Infrastructure brings the Django store."""

    name = "sharing.store"
    mode = Mode.ONE

    shares: Shares
    people: People


@contract
class Subject(Contract):
    """Something that can be shared by a private link, plugged in for its ``type`` by the package that owns it.

    ``place``, ``within``, ``can_share``, ``clean`` and ``about`` are asked for the person who shares; the thing may be
    in any place. ``view``, ``parts`` and ``file`` are asked as the system, in the thing's place, for a stranger who
    holds a link: answer only what a stranger may see of this one thing, and no names of people."""

    name = "sharing.subject"
    mode = Mode.ALL
    type: str = ""

    def place(self, ctx: Any, thing_id: str) -> UUID | None:
        """The place the thing belongs to, or None when there is no such thing."""
        raise NotImplementedError

    def within(self, ctx: Any, thing_id: str) -> str:
        """What the thing is part of, such as a section's document; shares of its parts go when that goes
        (``sharing.forget_within``). Empty when it is part of nothing."""
        return ""

    def can_share(self, ctx: Any, thing_id: str) -> bool:
        """May the person let strangers see the thing, and take that back?"""
        raise NotImplementedError

    def clean(self, ctx: Any, thing_id: str, options: dict[str, Any]) -> dict[str, Any]:
        """Check what the share should show, such as which version, and answer it as it is to be kept. Raise
        ``Rejected("options", code)`` for what does not fit. A thing without options takes none."""
        if options:
            raise Rejected("options", "sharing_no_options")
        return {}

    def about(self, ctx: Any, thing_ids: list[str]) -> dict[str, dict[str, Any]]:
        """For lists: ``{id: {"title": …, "link": …}}``. Leave out what has no title."""
        return {}

    def view(self, ctx: Any, thing_id: str, options: dict[str, Any]) -> dict[str, Any] | None:
        """What a holder sees first, or None when there is nothing to see any more."""
        raise NotImplementedError

    def parts(self, ctx: Any, thing_id: str, options: dict[str, Any], parts: list[str]) -> list[dict[str, Any]]:
        """More of a large thing, by the ids ``view`` gave. Raise ``Refused("no_such_shared_part")`` for one that is
        not in it."""
        raise Refused("no_such_shared_part")

    def file(self, ctx: Any, thing_id: str, options: dict[str, Any], part: str, file: str) -> dict[str, Any]:
        """A short-lived link to a file that the part names."""
        raise Refused("no_such_shared_part")


def store() -> Store:
    return registry.one("sharing.store")


def subject_of(type_: str) -> Subject | None:
    return types.serving("sharing.subject", type_)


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
        raise Conflict(code=exc.code) from None
