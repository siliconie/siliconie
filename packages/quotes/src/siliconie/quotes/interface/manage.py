"""Quotes (``manage``): the place sees requests for prices, writes quotes and sends them, and withdraws or cancels
them."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import quoting
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "quotes.read", "quotes.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Filter:
    status: str = ""


@query("quotes.request.list", permission=READ, audiences=MANAGE)
def request_list(ctx: Context, data: Filter) -> dict[str, Any]:
    found = store().asks.of(ctx.container.id, (data.status,) if data.status else ())
    return {"items": [shapes.ask(x) for x in found]}


@dataclass
class Close:
    id: UUID
    reason: str = ""


@command("quotes.request.close", permission=WRITE, audiences=MANAGE)
def request_close(ctx: Context, data: Close) -> dict[str, Any]:
    with refusals():
        return shapes.ask(quoting.close_ask(ctx, data.id, data.reason))


@dataclass
class QuoteFilter:
    status: str = ""
    request: UUID | None = None


@query("quotes.quote.list", permission=READ, audiences=MANAGE)
def quote_list(ctx: Context, data: QuoteFilter) -> dict[str, Any]:
    found = store().quotes.of(ctx.container.id, (data.status,) if data.status else (), data.request)
    return {"items": [shapes.quote(x) for x in found]}


@dataclass
class One:
    id: UUID


@query("quotes.quote.show", permission=READ, audiences=MANAGE)
def quote_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.quote(quoting.quote(ctx, data.id))


@dataclass
class QuoteSet:
    id: UUID | None = None  # none: a new draft
    request: UUID | None = None  # answering a request; or
    person: UUID | None = None  # quoting someone unasked
    title: str | None = None
    lines: list[dict[str, Any]] | None = None  # [{"description", "quantity", "unit", "unit_price"}]
    currency: str | None = None
    deposit_percent: int | None = None
    valid_until: str | None = None
    terms: str | None = None


@command("quotes.quote.set", permission=WRITE, audiences=MANAGE)
def quote_set(ctx: Context, data: QuoteSet) -> dict[str, Any]:
    """Write a draft, or change one. Sent quotes don't change: withdraw and write another."""
    given = {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}
    with refusals():
        return shapes.quote(quoting.set_quote(ctx, data.id, given))


@command("quotes.quote.send", permission=WRITE, audiences=MANAGE)
def quote_send(ctx: Context, data: One) -> dict[str, Any]:
    """Send a draft to the buyer; it can be accepted until its last day (14 days on, if none was given)."""
    with refusals():
        return shapes.quote(quoting.send(ctx, data.id))


@dataclass
class Withdraw:
    id: UUID
    reason: str = ""


@command("quotes.quote.withdraw", permission=WRITE, audiences=MANAGE)
def quote_withdraw(ctx: Context, data: Withdraw) -> dict[str, Any]:
    """Take a quote back; an accepted one is cancelled and what was paid sent back."""
    with refusals():
        return shapes.quote(quoting.withdraw(ctx, data.id, data.reason))


OPERATIONS = [request_list, request_close, quote_list, quote_show, quote_set, quote_send, quote_withdraw]
