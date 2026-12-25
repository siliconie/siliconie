"""Pledges: an amount promised to a fund over time. Their progress is what was given towards them."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .funds import fund
from .ports import as_uuid, now, store, today


def pledge(ctx: Context, key: Any, *, person: UUID | None = None) -> e.Pledge:
    p = store().pledges.get(as_uuid(key, "pledge") or UUID(int=0))
    if p is None or p.container_id != ctx.container.id or (person is not None and p.person_id != person):
        raise Refused("no_such_pledge")
    return p


def make(ctx: Context, person: UUID, given: dict[str, Any]) -> e.Pledge:
    f = fund(ctx, given.get("fund"))
    if f.status != e.ACTIVE:
        raise Refused("no_such_fund")
    frequency = given.get("frequency") or "one_time"
    if frequency not in e.FREQUENCIES:
        raise Rejected("frequency", "invalid_pledge_frequency")
    p = e.Pledge(id=new_id(), container_id=ctx.container.id, person_id=person, fund_id=f.id,
                 total=rules.amount(given.get("total"), "total"), currency=str(ctx.settings("giving.currency") or "TZS"),
                 starts_on=rules.day(given.get("starts_on") or today(ctx), "starts_on"), frequency=frequency,
                 instalment=rules.amount(given["instalment"], "instalment") if given.get("instalment") else Decimal("0"),
                 ends_on=rules.day(given["ends_on"], "ends_on") if given.get("ends_on") else None,
                 note=rules.text(given.get("note"), "note", 500), created_by=ctx.actor.id, created_at=now())
    if p.ends_on is not None and p.ends_on < p.starts_on:
        raise Rejected("ends_on", "ends_before_it_starts")
    if p.instalment > p.total:
        raise Rejected("instalment", "instalment_above_total")
    store().pledges.add(p)
    ctx.changed("giving.pledge", resource=p.id)
    return p


def cancel(ctx: Context, key: Any, reason: str, *, person: UUID | None = None) -> e.Pledge:
    p = store().pledges.locked(pledge(ctx, key, person=person).id)
    if p.status != e.ACTIVE:
        raise Refused("pledge_not_open")
    p.status, p.cancel_reason = e.CANCELLED, rules.text(reason, "reason", 300)
    store().pledges.save(p)
    ctx.changed("giving.pledge", resource=p.id)
    return p
