"""Quotes (``member``): anyone signed in asks a place for a price, sees the quotes sent to them, and accepts or
declines them."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import quoting
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
ASK = "quotes.ask"
PERMISSIONS = [ASK]


@dataclass
class Ask:
    title: str
    details: str = ""
    quantity: str = ""
    unit: str = ""
    needed_by: str | None = None
    contact_name: str = ""
    contact_phone: str = ""


@command("quotes.ask", permission=ASK, audiences=MEMBER)
def ask(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask this place for a price."""
    with refusals():
        return shapes.ask(quoting.make_ask(ctx, vars(data)))


@dataclass
class Nothing:
    pass


@query("quotes.requests", permission=ASK, audiences=MEMBER)
def requests(ctx: Context, data: Nothing) -> dict[str, Any]:
    """What I asked for, anywhere."""
    return {"items": [shapes.ask(x) for x in store().asks.by(ctx.actor.id)]}


@dataclass
class Close:
    id: UUID
    reason: str = ""


@command("quotes.request.withdraw", permission=ASK, audiences=MEMBER)
def request_withdraw(ctx: Context, data: Close) -> dict[str, Any]:
    """I don't need it any more."""
    with refusals():
        return shapes.ask(quoting.close_ask(ctx, data.id, data.reason or "Withdrawn", person=ctx.actor.id))


@query("quotes.mine", permission=ASK, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The quotes sent to me, anywhere."""
    return {"items": [shapes.quote(x) for x in store().quotes.to(ctx.actor.id)]}


@dataclass
class One:
    id: UUID


@command("quotes.accept", permission=ASK, audiences=MEMBER)
def accept(ctx: Context, data: One) -> dict[str, Any]:
    """Accept a quote: the deposit and the rest are billed, and their invoices are in the answer."""
    with refusals():
        return shapes.quote(quoting.accept(ctx, data.id))


@dataclass
class Decline:
    id: UUID
    reason: str = ""


@command("quotes.decline", permission=ASK, audiences=MEMBER)
def decline(ctx: Context, data: Decline) -> dict[str, Any]:
    with refusals():
        return shapes.quote(quoting.decline(ctx, data.id, data.reason))


OPERATIONS = [ask, requests, request_withdraw, mine, accept, decline]
