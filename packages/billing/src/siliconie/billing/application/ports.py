"""Billing's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotEntitled, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Instalments, Invoices, Payments


@contract
class Store(Contract):
    name = "billing.store"
    mode = Mode.ONE

    invoices: Invoices
    instalments: Instalments
    payments: Payments


def store() -> Store:
    return registry.one("billing.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


TIME_ZONE = "billing.time_zone"


def zone(ctx: Context) -> ZoneInfo:
    """The place's time zone (``billing.time_zone``): its invoices' dates are days there."""
    try:
        return ZoneInfo(str(ctx.settings(TIME_ZONE) or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def today(ctx: Context) -> date:
    """Today where the place is. Every \"is it due yet\" is asked of this day, never of the server's or UTC's."""
    return now().astimezone(zone(ctx)).date()


def entitled(there: Context, operation: str) -> bool:
    """Whether the place may still use billing, as its licence says."""
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


def require_entitled(there: Context, operation: str) -> None:
    if not entitled(there, operation):
        raise NotEntitled()


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
