"""A place's own rates, which win over the platform's there (``manage``)."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, command, page_of, query

from ..application import rates
from ..application.ports import refusals, store
from . import shapes
from .common import Convert, Filter, One, Record

MANAGE = ["manage"]
READ, WRITE = "fx.read", "fx.manage"
PERMISSIONS = [READ, WRITE]


@query("fx.rate.list", permission=READ, audiences=MANAGE)
def rate_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().rates.page(
        ctx.container.id, after, limit, data.base.upper(), data.quote.upper()), data, shapes.rate)


@command("fx.rate.record", permission=WRITE, audiences=MANAGE)
def rate_record(ctx: Context, data: Record) -> dict[str, Any]:
    with refusals():
        return shapes.rate(rates.record(ctx, ctx.container.id, vars(data)))


@command("fx.rate.delete", permission=WRITE, audiences=MANAGE)
def rate_delete(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        rates.remove(ctx, ctx.container.id, data.id)
    return {"deleted": True}


@query("fx.convert", permission=READ, audiences=MANAGE)
def convert(ctx: Context, data: Convert) -> dict[str, Any]:
    """Convert with the place's rate, or the platform's if it has none."""
    with refusals():
        return shapes.conversion(rates.convert(ctx.container.id, data.amount, data.base, data.quote, data.at))


OPERATIONS = [rate_list, rate_record, rate_delete, convert]
