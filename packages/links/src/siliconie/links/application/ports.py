"""Links' ports: its store, the things it joins and the kinds of link, as other packages plug them in."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain.entities import KindRules
from ..domain.errors import Refused, Rejected
from ..domain.repositories import Links, People


@contract
class Store(Contract):
    """Where links keeps its records. Infrastructure brings the Django store."""

    name = "links.store"
    mode = Mode.ONE

    links: Links
    people: People


@contract
class End(Contract):
    """Something links may join, plugged in for its ``type`` by the package that owns it, such as a document's item.
    Links refuses a type nobody plugged in, and never shows a thing ``can_see`` does not allow, nor a link to it.

    ``ctx`` is the asking person's; the thing may be in any place. Keep each call cheap: a map asks about many."""

    name = "links.end"
    mode = Mode.ALL
    type: str = ""

    def place(self, ctx: Any, thing_id: str) -> UUID | None:
        """The place the thing belongs to, or None when there is no such thing."""
        raise NotImplementedError

    def within(self, ctx: Any, thing_id: str) -> str:
        """What the thing is part of, such as an item's document; links of its parts go when that goes
        (``links.forget_within``). Empty when it is part of nothing."""
        return ""

    def can_see(self, ctx: Any, thing_id: str) -> bool:
        """May the person in ``ctx`` see the thing, and so its links?"""
        raise NotImplementedError

    def visible(self, ctx: Any, thing_ids: list[str]) -> set[str]:
        """Which of these the person may see. Override when one query answers for all of them."""
        return {t for t in thing_ids if self.can_see(ctx, t)}

    def can_link(self, ctx: Any, thing_id: str) -> bool:
        """May the person link from the thing, and decide what others suggest? Usually: may they change it."""
        return False

    def about(self, ctx: Any, thing_ids: list[str]) -> dict[str, dict[str, Any]]:
        """For lists and maps: ``{id: {"title": …, "link": …}}``. Leave out what has no title."""
        return {}


@contract
class Kind(Contract):
    """A kind of link, such as "supports", declared by a package. ``label`` reads from the thing it goes from
    ("supports"), ``inverse`` from the other ("supported by")."""

    name = "links.kind"
    mode = Mode.ALL
    kind: str = ""
    label: str = ""
    inverse: str = ""
    symmetric: bool = False
    acyclic: bool = False
    same_type: bool = False
    from_types: tuple[str, ...] = ()
    to_types: tuple[str, ...] = ()

    def rules(self) -> KindRules:
        return KindRules(self.kind, symmetric=self.symmetric, acyclic=self.acyclic, same_type=self.same_type,
                         from_types=tuple(self.from_types), to_types=tuple(self.to_types))


def store() -> Store:
    return registry.one("links.store")


def kinds() -> dict[str, Kind]:
    return {k.kind: k for k in registry.active("links.kind") if k.kind}


def kind_of(name: Any) -> Kind:
    found = kinds().get(str(name or ""))
    if found is None:
        raise Rejected("kind", "links_kind_unknown")
    return found


def end_of(type_: str) -> End | None:
    return types.serving("links.end", type_)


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
