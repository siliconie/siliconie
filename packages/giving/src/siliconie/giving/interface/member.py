"""Giving (``member``): the funds open to online giving, giving, one's own gifts, pledges and statements."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import gifts, pledging, statements
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

MEMBER = ["member"]
GIVE = "giving.give"
PERMISSIONS = [GIVE]


@dataclass
class Nothing:
    pass


@query("giving.funds", permission=GIVE, audiences=MEMBER)
def open_funds(ctx: Context, data: Nothing) -> dict[str, Any]:
    if not gifts.is_member(ctx):
        return {"items": []}
    return {"items": [shapes.fund(f) for f in store().funds.of(ctx.container.id)
                      if f.status == e.ACTIVE and f.online]}


@dataclass
class Give:
    fund: UUID
    amount: str
    account: str  # the number or card holder paying
    method: str | None = None
    network: str | None = None
    pledge: UUID | None = None  # one's own pledge this goes towards
    anonymous: bool = False
    note: str | None = None
    payer: dict[str, str] | None = None
    return_url: str | None = None


@command("giving.give", permission=GIVE, audiences=MEMBER)
def give(ctx: Context, data: Give) -> dict[str, Any]:
    """Give online. The gift counts, and gets its receipt number, once the payment comes through."""
    with refusals():
        if not gifts.is_member(ctx):
            raise Refused("no_such_fund")
        g, next_url = gifts.give(ctx, {k: getattr(data, k) for k in data.__dataclass_fields__})
    return {**shapes.gift(g), "next_url": next_url}


@dataclass
class Mine:
    since: date | None = None
    until: date | None = None


@query("giving.mine", permission=GIVE, audiences=MEMBER)
def mine(ctx: Context, data: Mine) -> dict[str, Any]:
    return {"items": [shapes.gift(g) for g in store().gifts.of(ctx.container.id, person=ctx.actor.id,
                                                              since=data.since, until=data.until)
                      if g.status in (e.RECORDED, e.PENDING)][:500]}


@query("giving.pledges.mine", permission=GIVE, audiences=MEMBER)
def my_pledges(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.pledge(p) for p in store().pledges.of(ctx.container.id, person=ctx.actor.id)]}


@dataclass
class Promise:
    fund: UUID
    total: str
    frequency: str = "one_time"
    instalment: str | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    note: str | None = None


@command("giving.pledge", permission=GIVE, audiences=MEMBER)
def pledge(ctx: Context, data: Promise) -> dict[str, Any]:
    with refusals():
        if not gifts.is_member(ctx):
            raise Refused("no_such_fund")
        return shapes.pledge(pledging.make(ctx, ctx.actor.id, {k: v for k in data.__dataclass_fields__
                                                                if (v := getattr(data, k)) is not None}))


@dataclass
class Cancel:
    id: UUID
    reason: str = ""


@command("giving.pledge.withdraw", permission=GIVE, audiences=MEMBER)
def withdraw(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.pledge(pledging.cancel(ctx, data.id, data.reason, person=ctx.actor.id))


@query("giving.statements.mine", permission=GIVE, audiences=MEMBER)
def my_statements(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.statement(s) for s in store().statements.of(ctx.container.id, person=ctx.actor.id)
                      if s.status == e.ISSUED]}


@dataclass
class One:
    id: UUID


@query("giving.statement.mine", permission=GIVE, audiences=MEMBER)
def my_statement(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.statement(statements.statement(ctx, data.id, person=ctx.actor.id))


OPERATIONS = [open_funds, give, mine, my_pledges, pledge, withdraw, my_statements, my_statement]
