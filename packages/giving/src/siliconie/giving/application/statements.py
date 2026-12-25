"""Giving statements: what a person gave in a year, by fund, kept as it was when issued."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import StatementIssued
from .ports import as_uuid, now, store, today


def issue(ctx: Context, person: UUID, year: int) -> e.Statement:
    if year < 2000 or year > today(ctx).year:
        raise Rejected("year", "out_of_range")
    funds = {f.id: f for f in store().funds.of(ctx.container.id)}
    gifts = [g for g in store().gifts.of(ctx.container.id, person=person, status=e.RECORDED,
                                         since=date(year, 1, 1), until=date(year, 12, 31))
             if funds.get(g.fund_id) and funds[g.fund_id].on_statements]
    if not gifts:
        raise Refused("nothing_given_that_year")
    for old in store().statements.of(ctx.container.id, person=person, year=year):
        if old.status == e.ISSUED:  # a new one replaces it
            old.status, old.void_reason = e.VOIDED, "Replaced by a newer statement"
            store().statements.save(old)
    lines = rules.by_fund(gifts, {k: f.name for k, f in funds.items()})
    s = e.Statement(id=new_id(), container_id=ctx.container.id, person_id=person, year=year,
                    number=rules.number(str(ctx.settings("giving.statement_prefix") or "GS"),
                                        store().counters.take(ctx.container.id, e.STATEMENT, year), year),
                    currency=gifts[0].currency, total=sum((g.amount for g in gifts), Decimal("0")),
                    lines=[{**x, "fund": str(x["fund"]), "amount": str(x["amount"])} for x in lines],
                    issued_by=ctx.actor.id, issued_at=now())
    store().statements.add(s)
    ctx.emit(StatementIssued(statement=s.id, container=s.container_id, person=person, year=year, total=str(s.total),
                             currency=s.currency))
    ctx.changed("giving.statement", resource=s.id)
    return s


def statement(ctx: Context, key: Any, *, person: UUID | None = None) -> e.Statement:
    s = store().statements.get(as_uuid(key, "statement") or UUID(int=0))
    if s is None or s.container_id != ctx.container.id or (person is not None and s.person_id != person):
        raise Refused("no_such_statement")
    return s


def void(ctx: Context, key: Any, reason: str) -> e.Statement:
    s = statement(ctx, key)
    if s.status != e.ISSUED:
        raise Refused("statement_voided")
    s.status, s.void_reason = e.VOIDED, rules.text(reason, "reason", 300, needed=True)
    store().statements.save(s)
    ctx.changed("giving.statement", resource=s.id)
    return s
