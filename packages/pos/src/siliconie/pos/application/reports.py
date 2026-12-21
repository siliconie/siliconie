"""Takings: what was sold over some days, by day, by way of paying and by cashier, with voided sales apart."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain.errors import Rejected
from .ports import store, today, zone

MOST_DAYS = 366


def _empty() -> dict[str, Any]:
    return {"count": 0, "total": Decimal("0.00"), "voided": 0, "voided_total": Decimal("0.00")}


def _add(into: dict[str, Any], row: dict[str, Any]) -> None:
    if row["status"] == e.VOIDED:
        into["voided"] += row["count"]
        into["voided_total"] += row["total"]
    else:
        into["count"] += row["count"]
        into["total"] += row["total"]


def summary(ctx: Context, start: date | None, end: date | None) -> dict[str, Any]:
    """From ``start`` to ``end``, both days included, where the place is; today if not said."""
    start = start or today(ctx)
    end = end or start
    if end < start:
        raise Rejected("end", "pos_end_before_start")
    if (end - start).days >= MOST_DAYS:
        raise Rejected("end", "pos_too_many_days")
    tz = zone(ctx)
    since = datetime.combine(start, time.min, tz)
    until = datetime.combine(end + timedelta(days=1), time.min, tz)
    days: dict[date, dict[str, Any]] = {}
    methods: dict[str, dict[str, Any]] = {}
    cashiers: dict[UUID | None, dict[str, Any]] = {}
    whole = _empty()
    for row in store().sales.summary(ctx.container.id, since, until, tz.key):
        for key, into in ((row["day"], days), (row["method"], methods), (row["created_by"], cashiers)):
            _add(into.setdefault(key, _empty()), row)
        _add(whole, row)
    return {"start": start, "end": end, "time_zone": tz.key, "totals": whole,
            "days": [{"day": k, **v} for k, v in sorted(days.items())],
            "methods": [{"method": k, **v} for k, v in sorted(methods.items())],
            "cashiers": [{"cashier": k, **v} for k, v in cashiers.items()]}
