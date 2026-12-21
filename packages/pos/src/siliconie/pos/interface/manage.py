"""The till (the ``manage`` audience): ringing up sales, seeing them, voiding them, and the day's takings."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, Invalid, Limit, Page, command, page_of, query

from ..application import reports, selling
from ..application.ports import refusals
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ = "pos.read"
SELL = "pos.sell"
VOID = "pos.void"
PERMISSIONS = [READ, SELL, VOID]
SELL_LIMIT = (Limit(120, 60, per="actor"), Limit(3000, 3600, per="actor"))


@dataclass
class NewSale:
    reference: str  # the till's own id for the sale: sending it again answers the first
    lines: list[dict[str, Any]] = field(default_factory=list)  # [{"variant", "quantity"}]; prices come from inventory
    method: str = "cash"  # cash, mobile_money or credit
    tendered: str = ""  # cash handed over; empty: the exact amount
    customer: UUID | None = None  # credit's customer, for a sale on credit
    phone: str = ""  # the buyer's phone, for mobile money
    network: str = ""
    note: str = ""
    sold_at: datetime | None = None  # when the till rang it up without a connection; empty: now


@command("pos.sale.create", permission=SELL, audiences=MANAGE, limits=SELL_LIMIT)
def create(ctx: Context, data: NewSale) -> dict[str, Any]:
    """Ring up a sale. Cash and credit are ``done`` at once. Mobile money is ``waiting`` while the buyer confirms on
    their phone, then ``done`` or ``failed``: follow it with ``pos.sale.show``. Selling on credit also needs
    ``credit.charge``."""
    with refusals():
        return shapes.sale(selling.sell(ctx, data.reference, data.lines, data.method, tendered=data.tendered,
                                        customer=data.customer, phone=data.phone, network=data.network,
                                        note=data.note, sold_at=data.sold_at))


@dataclass
class Sales(Page):
    status: str = ""  # waiting, done, failed or voided; empty: all
    method: str = ""
    cashier: UUID | None = None
    since: datetime | None = None  # those made or changed since, for a till catching up


@query("pos.sale.list", permission=READ, audiences=MANAGE)
def sale_list(ctx: Context, data: Sales) -> dict[str, Any]:
    """The place's sales, oldest first."""
    if data.status and data.status not in e.STATUSES:
        raise Invalid(fields={"status": "pos_bad_status"})
    if data.method and data.method not in e.METHODS:
        raise Invalid(fields={"method": "pos_bad_method"})
    return page_of(ctx, lambda after, limit: _page(ctx, data, after, limit), data, shapes.sale)


def _page(ctx: Context, data: Sales, after: str | None, limit: int) -> list[e.Sale]:
    from ..application.ports import store

    return store().sales.page(ctx.container.id, status=data.status, method=data.method, cashier=data.cashier,
                              since=data.since, after=after, limit=limit)


@dataclass
class One:
    id: UUID


@query("pos.sale.show", permission=READ, audiences=MANAGE)
def sale_show(ctx: Context, data: One) -> dict[str, Any]:
    """A sale as its receipt shows it, with the place's name."""
    with refusals():
        s = selling.get(ctx, data.id)
    return {**shapes.sale(s), "place_name": containers.names([s.container_id]).get(s.container_id, "")}


@command("pos.sale.check", permission=SELL, audiences=MANAGE)
def sale_check(ctx: Context, data: One) -> dict[str, Any]:
    """Ask now what became of a mobile money sale's payment, when the buyer says they paid."""
    with refusals():
        return shapes.sale(selling.check(ctx, data.id))


@dataclass
class Void:
    id: UUID
    reason: str


@command("pos.sale.void", permission=VOID, audiences=MANAGE)
def sale_void(ctx: Context, data: Void) -> dict[str, Any]:
    """Call a sale off: the stock comes back and the money is put right: cash out of the books, credit called off,
    mobile money sent back."""
    with refusals():
        return shapes.sale(selling.void(ctx, data.id, data.reason))


@dataclass
class Takings:
    start: date | None = None  # the first day, where the place is; empty: today
    end: date | None = None  # the last day; empty: the first


@query("pos.summary", permission=READ, audiences=MANAGE)
def summary(ctx: Context, data: Takings) -> dict[str, Any]:
    """What was sold, by day, by way of paying and by cashier. Voided sales are counted apart, never in the totals."""
    with refusals():
        found = reports.summary(ctx, data.start, data.end)
    people = identity.actors([c["cashier"] for c in found["cashiers"] if c["cashier"]])
    names = {k: a.display_name for k, a in people.items()}
    return shapes.summary(found, names)


OPERATIONS = [create, sale_list, sale_show, sale_check, sale_void, summary]
