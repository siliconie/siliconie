"""The platform's rates, kept by its staff (``platform``)."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, command, page_of, query

from ..application import rates
from ..application.ports import refusals, store
from . import shapes
from .common import Convert, Filter, One, Record

PLATFORM = ["platform"]
READ, WRITE = "fx.platform.read", "fx.platform.manage"
PERMISSIONS = [READ, WRITE]


@query("fx.platform.rate.list", permission=READ, audiences=PLATFORM)
def rate_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().rates.page(
        None, after, limit, data.base.upper(), data.quote.upper()), data, shapes.rate)


@command("fx.platform.rate.record", permission=WRITE, audiences=PLATFORM)
def rate_record(ctx: Context, data: Record) -> dict[str, Any]:
    with refusals():
        return shapes.rate(rates.record(ctx, None, vars(data)))


@command("fx.platform.rate.delete", permission=WRITE, audiences=PLATFORM)
def rate_delete(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        rates.remove(ctx, None, data.id)
    return {"deleted": True}


@query("fx.platform.convert", permission=READ, audiences=PLATFORM)
def convert(ctx: Context, data: Convert) -> dict[str, Any]:
    with refusals():
        return shapes.conversion(rates.convert(None, data.amount, data.base, data.quote, data.at))


OPERATIONS = [rate_list, rate_record, rate_delete, convert]
