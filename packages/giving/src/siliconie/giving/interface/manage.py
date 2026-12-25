"""Giving, for the place's treasury (``manage``): funds, recording and voiding gifts, totals, pledges and giving
statements."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import funds, gifts, pledging, statements
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE, RECORD = "giving.read", "giving.manage", "giving.record"
PERMISSIONS = [READ, WRITE, RECORD]


def given_of(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


@dataclass
class Nothing:
    pass


@query("giving.fund.list", permission=READ, audiences=MANAGE)
def fund_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.fund(f) for f in store().funds.of(ctx.container.id)]}


@dataclass
class FundSet:
    id: UUID | None = None  # none: a new fund
    name: str | None = None
    code: str | None = None
    category: str | None = None  # tithe, offering, thanksgiving, first_fruits, building, missions, welfare...
    description: str | None = None
    online: bool | None = None
    on_statements: bool | None = None
    sort_order: int | None = None
    status: str | None = None


@command("giving.fund.set", permission=WRITE, audiences=MANAGE)
def fund_set(ctx: Context, data: FundSet) -> dict[str, Any]:
    with refusals():
        return shapes.fund(funds.set_fund(ctx, data.id, given_of(data)))


@dataclass
class Record:
    fund: UUID
    amount: str
    method: str = "cash"  # cash, mobile_money, bank_transfer, cheque, card or other
    given_on: date | None = None  # none: today
    person: UUID | None = None
    donor_name: str | None = None
    anonymous: bool = False
    pledge: UUID | None = None
    reference: str | None = None
    note: str | None = None


@command("giving.gift.record", permission=RECORD, audiences=MANAGE)
def gift_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Record a gift given by hand. It gets its receipt number at once."""
    with refusals():
        return shapes.gift(gifts.record(ctx, given_of(data)), treasury=True)


@dataclass
class Void:
    id: UUID
    reason: str


@command("giving.gift.void", permission=WRITE, audiences=MANAGE)
def gift_void(ctx: Context, data: Void) -> dict[str, Any]:
    """Void a wrong gift; enter it again if need be. A gift given online is refunded where payments can."""
    with refusals():
        return shapes.gift(gifts.void(ctx, data.id, data.reason), treasury=True)


@dataclass
class Gifts:
    since: date | None = None
    until: date | None = None
    fund: UUID | None = None
    person: UUID | None = None
    status: str = ""


@query("giving.gift.list", permission=READ, audiences=MANAGE)
def gift_list(ctx: Context, data: Gifts) -> dict[str, Any]:
    return {"items": [shapes.gift(g, treasury=True) for g in
                      store().gifts.of(ctx.container.id, since=data.since, until=data.until, fund=data.fund,
                                       person=data.person, status=data.status)[:500]]}


@dataclass
class Span:
    since: date | None = None
    until: date | None = None


@query("giving.totals", permission=READ, audiences=MANAGE)
def totals(ctx: Context, data: Span) -> dict[str, Any]:
    """What was given, by fund and by method."""
    return gifts.totals(ctx, data.since, data.until)


@dataclass
class Pledges:
    person: UUID | None = None
    status: str = ""


@query("giving.pledge.list", permission=READ, audiences=MANAGE)
def pledge_list(ctx: Context, data: Pledges) -> dict[str, Any]:
    return {"items": [shapes.pledge(p) for p in
                      store().pledges.of(ctx.container.id, person=data.person, status=data.status)]}


@dataclass
class PledgeFor:
    person: UUID
    fund: UUID
    total: str
    frequency: str = "one_time"  # one_time, weekly, monthly, quarterly or yearly
    instalment: str | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    note: str | None = None


@command("giving.pledge.make", permission=RECORD, audiences=MANAGE)
def pledge_make(ctx: Context, data: PledgeFor) -> dict[str, Any]:
    with refusals():
        return shapes.pledge(pledging.make(ctx, data.person, given_of(data)))


@command("giving.pledge.cancel", permission=RECORD, audiences=MANAGE)
def pledge_cancel(ctx: Context, data: Void) -> dict[str, Any]:
    with refusals():
        return shapes.pledge(pledging.cancel(ctx, data.id, data.reason))


@dataclass
class Issue:
    person: UUID
    year: int


@command("giving.statement.issue", permission=WRITE, audiences=MANAGE)
def statement_issue(ctx: Context, data: Issue) -> dict[str, Any]:
    """A person's giving statement for a year; a newer one replaces the last."""
    with refusals():
        return shapes.statement(statements.issue(ctx, data.person, data.year))


@dataclass
class Statements:
    person: UUID | None = None
    year: int | None = None


@query("giving.statement.list", permission=READ, audiences=MANAGE)
def statement_list(ctx: Context, data: Statements) -> dict[str, Any]:
    return {"items": [shapes.statement(s) for s in
                      store().statements.of(ctx.container.id, person=data.person, year=data.year)]}


@command("giving.statement.void", permission=WRITE, audiences=MANAGE)
def statement_void(ctx: Context, data: Void) -> dict[str, Any]:
    with refusals():
        return shapes.statement(statements.void(ctx, data.id, data.reason))


OPERATIONS = [fund_list, fund_set, gift_record, gift_void, gift_list, totals, pledge_list, pledge_make,
              pledge_cancel, statement_issue, statement_list, statement_void]
