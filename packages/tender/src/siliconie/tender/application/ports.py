"""Tender's ports: its store, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotFound, contract, registry
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from ..domain.repositories import Addenda, Awards, Bids, Invitations, Questions, Tenders

TENDER, BID, AWARD = "tender.tender", "tender.bid", "tender.award"  # as other packages know them


@contract
class Store(Contract):
    """Where tender keeps its records. Infrastructure brings the Django store."""

    name = "tender.store"
    mode = Mode.ONE

    tenders: Tenders
    addenda: Addenda
    questions: Questions
    invitations: Invitations
    bids: Bids
    awards: Awards


def store() -> Store:
    return registry.one("tender.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def zone(ctx: Context) -> ZoneInfo:
    try:
        return ZoneInfo(str(ctx.settings("tender.time_zone") or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def closing_day(tender: e.Tender) -> date | None:
    """The day it closes where the buyer is: credentials must hold on it."""
    if tender.closes_at is None:
        return None
    with system_context(tender.container_id) as there:
        return tender.closes_at.astimezone(zone(there)).date()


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
