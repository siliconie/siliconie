"""Versions' ports: its store, the kinds other packages plug in, files, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry, types

from ..domain import entities as e
from ..domain.content import ItemType
from ..domain.errors import Refused, Rejected
from ..domain.repositories import Branches, Contents, Editions, Items, People, Repositories, Revisions

KIND, FILES = "versions.kind", "versions.files"


@contract
class Store(Contract):
    """Where versions keeps its records. Infrastructure brings the Django store."""

    name = "versions.store"
    mode = Mode.ONE

    repositories: Repositories
    branches: Branches
    items: Items
    contents: Contents
    revisions: Revisions
    editions: Editions
    people: People


@contract
class Kind(Contract):
    """A kind of repository: what its items may be. The package that owns it declares a type that extends
    ``versions.repository`` and plugs one of these in for it."""

    name = KIND
    mode = Mode.ALL
    type: str = ""
    label: Any = ""  # what people call one: "Course"
    managed: bool = False  # True: only the owning package, through the API, shows and changes these
    items: tuple[ItemType, ...] = ()

    def clean(self, item_type: str, title: str, body: str, fields: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
        """Check an item beyond its fields, and answer it as it is to be kept. Raise ``Rejected(field, code)``."""
        return title, body, fields


@contract
class Files(Contract):
    """Where files named in fields are kept. Served through ``storage`` where that is installed."""

    name = FILES
    mode = Mode.ALL

    def start(self, ctx: Any, name: str, content_type: str, size: int) -> dict[str, Any]:
        """``{"file", "upload"}``: the new file and where to send its bytes."""
        raise NotImplementedError

    def ready(self, ctx: Any, file_id: str) -> bool:
        """Is it a file of this place, uploaded for versions, with its bytes there?"""
        raise NotImplementedError

    def link(self, ctx: Any, file_id: str) -> dict[str, Any]:
        raise NotImplementedError

    def copy(self, ctx: Any, file_id: str, there: Any) -> str:
        """The same file for a repository of another place, where ``there`` is."""
        raise NotImplementedError

    def remove(self, ctx: Any, file_id: str) -> None:
        raise NotImplementedError


def store() -> Store:
    return registry.one("versions.store")


def files() -> Files:
    for found in registry.active(FILES):
        return found
    raise Refused("versions_no_files")


def kinds() -> dict[str, Kind]:
    """Every kind that can be made, with what serves it: its own plug-in, else its nearest ancestor's."""
    plugged = {k.type: k for k in registry.active(KIND) if k.type}
    out: dict[str, Kind] = {}
    for name in types.descendants(e.REPOSITORY, concrete=True):
        found = next((plugged[t] for t in types.lineage(name) if t in plugged), None)
        if found is not None:
            out[name] = found
    return out


def kind_of(name: str) -> Kind | None:
    return kinds().get(name)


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
