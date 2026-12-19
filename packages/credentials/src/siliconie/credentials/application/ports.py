"""Credentials' ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotFound, contract, registry

from siliconie.container.interface import api as containers

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Checks, Kinds, Records, Shares


@contract
class Store(Contract):
    """Where credentials keeps its records. Infrastructure brings the Django store."""

    name = "credentials.store"
    mode = Mode.ONE

    kinds: Kinds
    records: Records
    shares: Shares
    checks: Checks


def store() -> Store:
    return registry.one("credentials.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(ctx: Context) -> ZoneInfo:
    try:
        return ZoneInfo(str(ctx.settings("credentials.time_zone") or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def today(ctx: Context) -> date:
    """Today where the place is."""
    return now().astimezone(zone(ctx)).date()


def reach(ctx: Context) -> tuple[UUID, ...]:
    """The places whose kinds and checks count here: the platform first, then from the top down to this place.
    Organisations stand beside the platform's root, not inside it, so it is named apart."""
    root, path = containers.root(), tuple(ctx.container.path)
    return path if root is None or root.id in path else (root.id, *path)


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
