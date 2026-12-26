"""Sitelogs' ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Logs, Sites


@contract
class Store(Contract):
    """Where sitelogs keeps its records. Infrastructure brings the Django store."""

    name = "sitelogs.store"
    mode = Mode.ONE

    sites: Sites
    logs: Logs


def store() -> Store:
    return registry.one("sitelogs.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    return now().date()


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
        if exc.code.startswith("not_your_"):
            raise Forbidden(code=exc.code) from None
        raise Conflict(code=exc.code) from None


@contract
class Members(Contract):
    """Who belongs to the place. Infrastructure asks the container package."""

    name = "sitelogs.members"
    mode = Mode.ONE

    def in_place(self, place: UUID, person: UUID) -> bool:
        raise NotImplementedError


def members() -> Members:
    return registry.one("sitelogs.members")


@contract
class AboutSite(Contract):
    """What other packages know about a site over a period: inspections, defects. Each answers under its name."""

    name = "sitelogs.about_site"
    mode = Mode.ALL
    key = ""

    def summary(self, place: UUID, site: UUID, first: date, last: date, tz: ZoneInfo) -> dict[str, Any]:
        """For the days first to last, counted in ``tz``."""
        raise NotImplementedError


def about_site(ctx: Any, site: UUID, first: date, last: date) -> dict[str, Any]:
    return {p.key: p.summary(ctx.container.id, site, first, last, zone(ctx))
            for p in registry.active("sitelogs.about_site")}


def zone(ctx: Any) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("sitelogs.time_zone") or "Africa/Dar_es_Salaam"))


def local_today(ctx: Any) -> date:
    return now().astimezone(zone(ctx)).date()
