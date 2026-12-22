"""Pay: lines (base pay, allowances, bonuses) changed through proposals that someone other than the proposer, and
other than the person paid, approves."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Decided, Proposed
from .ports import as_uuid, now, pay_range, store, team_of, today

END = "end"
CHANGE_KINDS = (*e.LINE_KINDS, END)


def change(ctx: Context, change_id: Any, *, lock: bool = False) -> e.Change:
    key = as_uuid(change_id, "id") or new_id()
    found = (store().changes.locked if lock else store().changes.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_change")
    return found


def on(place: UUID, person: UUID, day: date | None = None) -> list[e.Line]:
    return store().lines.on(place, person, day or today())


def totals(lines: list[e.Line]) -> dict[str, Decimal]:
    """A month's pay by currency: base and allowances; bonuses paid once are left out."""
    out: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for x in lines:
        out[x.currency] += rules.monthly(x.amount, x.frequency)
    return dict(out)


def _day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(field, "invalid") from None


def _outside(place: UUID, person: UUID, amount: Decimal, currency: str, frequency: str) -> bool:
    found = pay_range(place, person)
    if not found or found.get("currency") != currency:
        return False
    month = rules.monthly(amount, frequency)
    low, high = found.get("pay_min"), found.get("pay_max")
    return (low is not None and month < low) or (high is not None and month > high)


def propose(ctx: Context, person: Any, given: dict[str, Any], *, as_manager: bool) -> e.Change:
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "compensation_not_a_member")
    if as_manager and who not in team_of(ctx.container.id, ctx.actor.id):
        raise Rejected("person", "not_in_your_team")
    kind = given.get("kind")
    if kind not in CHANGE_KINDS:
        raise Rejected("kind", "invalid_change_kind")
    x = e.Change(id=new_id(), container_id=ctx.container.id, person_id=who, kind=kind, reason="",
                 note=rules.text(given.get("note"), "note", 2000), proposed_by=ctx.actor.id, created_at=now())
    if kind == END:
        line = store().lines.get(as_uuid(given.get("line"), "line") or new_id())
        if line is None or line.person_id != who or line.container_id != ctx.container.id:
            raise Rejected("line", "no_such_line")
        ends = _day(given.get("end_on"), "end_on") or today()
        if ends < line.start_on or (line.end_on is not None and line.end_on <= ends):
            raise Rejected("end_on", "invalid_end_day")
        x.ends_line_id, x.end_on, x.reason, x.name = line.id, ends, "end", line.name
    else:
        x.amount = rules.money(given.get("amount"), "amount", needed=True)
        x.currency = rules.currency(given.get("currency"))
        x.frequency = "once" if kind == e.BONUS else (given.get("frequency") or "monthly")
        if x.frequency not in e.FREQUENCIES or (kind != e.BONUS and x.frequency == "once"):
            raise Rejected("frequency", "invalid_frequency")
        x.start_on = _day(given.get("start_on"), "start_on") or today()
        x.end_on = _day(given.get("end_on"), "end_on") if kind == e.ALLOWANCE else None
        if x.end_on is not None and x.end_on < x.start_on:
            raise Rejected("end_on", "ends_before_it_starts")
        default = {e.BASE: "Base pay", e.BONUS: "Bonus", e.ALLOWANCE: ""}[kind]
        x.name = rules.text(given.get("name") or default, "name", 100, needed=True)
        x.reason = given.get("reason") or {e.BASE: "raise", e.BONUS: "bonus", e.ALLOWANCE: "allowance"}[kind]
        if x.reason not in e.REASONS:
            raise Rejected("reason", "invalid_reason")
        if kind == e.BASE:
            x.outside_range = _outside(ctx.container.id, who, x.amount, x.currency, x.frequency)
            if any(c.kind == e.BASE and c.person_id == who and c.status == e.PROPOSED
                   for c in store().changes.page(ctx.container.id, None, 50, status=e.PROPOSED, person=who)):
                raise Refused("change_open")
    store().changes.add(x)
    ctx.emit(Proposed(change=x.id, person=who, container=x.container_id))
    return x


def _apply(x: e.Change) -> None:
    s = store()
    if x.kind == END:
        line = s.lines.locked(x.ends_line_id)
        if line is None or (line.end_on is not None and line.end_on <= x.end_on):
            raise Refused("line_ended")
        line.end_on = x.end_on
        s.lines.save(line)
        return
    if x.kind == e.BASE:
        for line in s.lines.of(x.container_id, x.person_id):
            if line.kind != e.BASE or (line.end_on is not None and line.end_on < x.start_on):
                continue
            if line.start_on >= x.start_on:
                raise Refused("pay_overlaps")
            line.end_on = x.start_on - timedelta(days=1)
            s.lines.save(line)
    s.lines.add(e.Line(id=new_id(), container_id=x.container_id, person_id=x.person_id, kind=x.kind, name=x.name,
                       amount=x.amount, currency=x.currency, frequency=x.frequency, start_on=x.start_on,
                       end_on=x.end_on, change_id=x.id))


def decide(ctx: Context, change_id: Any, approve: bool, note: Any) -> e.Change:
    x = change(ctx, change_id, lock=True)
    if x.status != e.PROPOSED:
        raise Refused("change_decided")
    if ctx.actor.id in (x.proposed_by, x.person_id):
        raise Refused("approve_someone_else")
    x.decision_note = rules.text(note, "note", 2000, needed=not approve)
    if approve:
        _apply(x)
    x.status, x.decided_by, x.decided_at = (e.APPLIED if approve else e.DECLINED), ctx.actor.id, now()
    store().changes.save(x)
    ctx.emit(Decided(change=x.id, person=x.person_id, container=x.container_id, status=x.status,
                     proposed_by=x.proposed_by))
    return x


def cancel(ctx: Context, change_id: Any) -> e.Change:
    x = change(ctx, change_id, lock=True)
    if x.proposed_by != ctx.actor.id:
        raise Refused("no_such_change")
    if x.status != e.PROPOSED:
        raise Refused("change_decided")
    x.status, x.decided_at = e.CANCELLED, now()
    store().changes.save(x)
    return x


def at_once(ctx: Context, x: e.Change) -> e.Change:
    """Where the place lets one person change pay (``compensation.two_person`` off): applied as proposed, unless it
    is their own."""
    if x.person_id == ctx.actor.id:
        return x
    _apply(x)
    x.status, x.decided_by, x.decided_at = e.APPLIED, ctx.actor.id, now()
    store().changes.save(x)
    ctx.emit(Decided(change=x.id, person=x.person_id, container=x.container_id, status=x.status,
                     proposed_by=x.proposed_by))
    return x
