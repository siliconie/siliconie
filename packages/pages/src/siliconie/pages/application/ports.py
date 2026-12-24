"""Pages' ports: its store, pictures from the media library, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Sites


@contract
class Store(Contract):
    """Where pages keeps its records. Infrastructure brings the Django store."""

    name = "pages.store"
    mode = Mode.ONE

    sites: Sites


@contract
class Pictures(Contract):
    """Pictures for pages from the place's media library, where media is installed: a link to show one, and a note
    of which ones the published site uses."""

    name = "pages.pictures"
    mode = Mode.ONE

    def link(self, ctx: Any, asset_id: str) -> dict[str, Any] | None:
        """``{"url", "alt"}``, or None when there is no such picture."""
        return None

    def published(self, ctx: Any, site_id: UUID, asset_ids: list[str]) -> None:
        """The published site now shows these."""


def store() -> Store:
    return registry.one("pages.store")


def pictures() -> Pictures | None:
    found = registry.active("pages.pictures")
    return found[0] if found else None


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
