"""Rules (set by the receiving place) and remittances (prepared by the sending place, answered by the receiver)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules as r
from ..domain.errors import Refused, Rejected
from .events import Confirmed, Disputed, Submitted
from .ports import as_uuid, basis, now, places, store, today

RULE_FIELDS = ("name", "basis", "basis_value", "percent", "effective_from", "effective_to", "applies_to", "due_days",
               "active", "note")


# rules: the receiving place --------------------------------------------------------------------------------------

def rule(ctx: Context, key: Any) -> e.Rule:
    found = store().rules.get(as_uuid(key, "rule") or UUID(int=0))
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_remittance_rule")
    return found


def set_rule(ctx: Context, key: Any, given: dict[str, Any]) -> e.Rule:
    if key is None:
        if len(store().rules.of([ctx.container.id])) >= e.MOST_RULES:
            raise Refused("too_many_remittance_rules")
        x = e.Rule(id=new_id(), container_id=ctx.container.id, name="", basis="", basis_value="",
                   percent=Decimal("0"), effective_from=today(ctx), created_by=ctx.actor.id, created_at=now())
        new = True
    else:
        x, new = rule(ctx, key), False
    if new or "name" in given:
        x.name = r.text(given.get("name"), "name", 120, needed=True)
    if new or "basis" in given or "basis_value" in given:
        b = basis(str(given.get("basis", x.basis) or ""))
        value = str(given.get("basis_value", x.basis_value) or "")
        if b is None:
            raise Rejected("basis", "no_such_remittance_basis")
        if value not in {str(v["value"]) for v in b.values()}:
            raise Rejected("basis_value", "no_such_remittance_basis")
        x.basis, x.basis_value = b.key, value
    if new or "percent" in given:
        x.percent = r.percent(given.get("percent"))
    if "effective_from" in given and given["effective_from"]:
        x.effective_from = given["effective_from"]
    if "effective_to" in given:
        x.effective_to = given["effective_to"] or None
    if x.effective_to is not None and x.effective_to < x.effective_from:
        raise Rejected("effective_to", "ends_before_it_starts")
    if "applies_to" in given:
        if given["applies_to"] not in (e.CHILDREN, e.DESCENDANTS):
            raise Rejected("applies_to", "invalid_remittance_reach")
        x.applies_to = given["applies_to"]
    if "due_days" in given:
        days = int(given["due_days"])
        if not 0 <= days <= 90:
            raise Rejected("due_days", "out_of_range")
        x.due_days = days
    if "active" in given:
        x.active = bool(given["active"])
    if "note" in given:
        x.note = r.text(given["note"], "note", 500)
    (store().rules.add if new else store().rules.save)(x)
    ctx.changed("remittances.rule", resource=x.id)
    return x


# what a place owes: the sending place ----------------------------------------------------------------------------

def _owed(ctx: Context, first: date) -> dict[UUID, list[e.Rule]]:
    """The rules of the places above that reach this place in the month, by receiving place, nearest first."""
    above = places().ancestors(ctx.container.id)
    by_place: dict[UUID, list[e.Rule]] = {p: [] for p in above}
    last = r.month_end(first)
    for x in store().rules.of(above):
        reach = above.index(x.container_id) if x.container_id in above else None
        if reach is None or not x.applies(first, last):
            continue
        if x.applies_to == e.CHILDREN and reach != 0:
            continue
        by_place[x.container_id].append(x)
    return {p: found for p, found in by_place.items() if found}


def _lines(ctx: Context, rules_: list[e.Rule], first: date) -> list[dict[str, Any]]:
    last = r.month_end(first)
    out = []
    for x in sorted(rules_, key=lambda y: (y.name, str(y.id))):
        b = basis(x.basis)
        income = b.income(ctx, x.basis_value, first, last) if b is not None else Decimal("0.00")
        out.append({"rule": str(x.id), "name": x.name, "basis": x.basis, "basis_value": x.basis_value,
                    "percent": str(x.percent), "income": str(income), "due": str(r.share(income, x.percent))})
    return out


def owed(ctx: Context, month: Any) -> list[dict[str, Any]]:
    """What this place owes each place above for a month, worked out now, and any remittance already started."""
    first = r.month(month)
    found = _owed(ctx, first)
    names = places().names(list(found))
    out = []
    for recipient, rules_ in found.items():
        lines = _lines(ctx, rules_, first)
        started = store().remittances.open_for(ctx.container.id, recipient, first)
        out.append({"recipient": recipient, "recipient_name": names.get(recipient, ""), "month": first,
                    "lines": lines, "total_due": str(sum((Decimal(x["due"]) for x in lines), Decimal("0.00"))),
                    "due_on": r.due_on(first, max(x.due_days for x in rules_)),
                    "remittance": started.id if started else None})
    return out


def remittance(ctx: Context, key: Any, *, lock: bool = False, received: bool = False) -> e.Remittance:
    k = as_uuid(key, "remittance") or UUID(int=0)
    x = store().remittances.locked(k) if lock else store().remittances.get(k)
    mine = x is not None and (x.recipient_id if received else x.container_id) == ctx.container.id
    if not mine:
        raise Refused("no_such_remittance")
    return x


def prepare(ctx: Context, recipient: Any, month: Any) -> e.Remittance:
    first = r.month(month)
    to = as_uuid(recipient, "recipient")
    if first > today(ctx).replace(day=1):
        raise Rejected("month", "remittance_month_ahead")
    found = _owed(ctx, first)
    if to not in found:
        raise Refused("nothing_owed_there")
    if store().remittances.open_for(ctx.container.id, to, first) is not None:
        raise Refused("remittance_started_already")
    lines = _lines(ctx, found[to], first)
    x = e.Remittance(id=new_id(), container_id=ctx.container.id, recipient_id=to, month=first,
                     currency=str(ctx.settings("remittances.currency") or "TZS"),
                     total_due=sum((Decimal(y["due"]) for y in lines), Decimal("0.00")),
                     due_on=r.due_on(first, max(y.due_days for y in found[to])), lines=lines,
                     prepared_by=ctx.actor.id, created_at=now())
    store().remittances.add(x)
    ctx.changed("remittances.remittance", resource=x.id)
    return x


def recalculate(ctx: Context, key: Any) -> e.Remittance:
    """Work a draft or disputed remittance out again from today's income and rules; it is a draft again."""
    x = remittance(ctx, key, lock=True)
    if x.status not in (e.DRAFT, e.DISPUTED):
        raise Refused("remittance_not_open")
    rules_ = _owed(ctx, x.month).get(x.recipient_id, [])
    x.lines = _lines(ctx, rules_, x.month)
    x.total_due = sum((Decimal(y["due"]) for y in x.lines), Decimal("0.00"))
    x.status = e.DRAFT
    store().remittances.save(x)
    ctx.changed("remittances.remittance", resource=x.id)
    return x


def submit(ctx: Context, key: Any, given: dict[str, Any]) -> e.Remittance:
    """Record that it was paid: how much, when, how and its reference."""
    x = remittance(ctx, key, lock=True)
    if x.status != e.DRAFT:
        raise Refused("remittance_not_a_draft")
    if x.total_due <= 0:
        raise Refused("nothing_to_remit")
    method = given.get("method") or "bank_transfer"
    if method not in e.METHODS:
        raise Rejected("method", "invalid_remittance_method")
    x.paid_amount = r.money(given.get("paid_amount", x.total_due), "paid_amount")
    x.paid_on = given.get("paid_on") or today(ctx)
    if x.paid_on > today(ctx):
        raise Rejected("paid_on", "paid_in_the_future")
    x.method, x.reference = method, r.text(given.get("reference"), "reference", 120)
    x.submit_note = r.text(given.get("note"), "note", 500)
    x.status, x.submitted_at, x.submitted_by = e.SUBMITTED, now(), ctx.actor.id
    store().remittances.save(x)
    ctx.emit(Submitted(remittance=x.id, container=x.container_id, recipient=x.recipient_id, month=str(x.month)[:7],
                       total_due=str(x.total_due), paid_amount=str(x.paid_amount)))
    ctx.changed("remittances.remittance", resource=x.id)
    return x


def cancel(ctx: Context, key: Any) -> e.Remittance:
    x = remittance(ctx, key, lock=True)
    if x.status not in e.OPEN:
        raise Refused("remittance_not_open")
    x.status = e.CANCELLED
    store().remittances.save(x)
    ctx.changed("remittances.remittance", resource=x.id)
    return x


# answering: the receiving place ----------------------------------------------------------------------------------

def confirm(ctx: Context, key: Any, received: Any = None, note: str = "") -> e.Remittance:
    x = remittance(ctx, key, lock=True, received=True)
    if x.status != e.SUBMITTED:
        raise Refused("remittance_not_submitted")
    x.received_amount = r.money(received, "received_amount") if received not in (None, "") else x.paid_amount
    x.status, x.responded_at, x.responded_by = e.CONFIRMED, now(), ctx.actor.id
    x.response_note = r.text(note, "note", 500)
    store().remittances.save(x)
    ctx.emit(Confirmed(remittance=x.id, container=x.container_id, recipient=x.recipient_id, month=str(x.month)[:7],
                       received_amount=str(x.received_amount), preparer=x.prepared_by))
    ctx.changed("remittances.remittance", resource=x.id)
    return x


def dispute(ctx: Context, key: Any, reason: str) -> e.Remittance:
    x = remittance(ctx, key, lock=True, received=True)
    if x.status != e.SUBMITTED:
        raise Refused("remittance_not_submitted")
    x.status, x.responded_at, x.responded_by = e.DISPUTED, now(), ctx.actor.id
    x.response_note = r.text(reason, "reason", 500, needed=True)
    store().remittances.save(x)
    ctx.emit(Disputed(remittance=x.id, container=x.container_id, recipient=x.recipient_id, month=str(x.month)[:7],
                      reason=x.response_note, preparer=x.prepared_by))
    ctx.changed("remittances.remittance", resource=x.id)
    return x


def shape(x: e.Remittance, names: dict[UUID, str] | None = None) -> dict[str, Any]:
    names = names if names is not None else places().names([x.container_id, x.recipient_id])
    return {"id": x.id, "from": x.container_id, "from_name": names.get(x.container_id, ""),
            "to": x.recipient_id, "to_name": names.get(x.recipient_id, ""), "month": x.month,
            "currency": x.currency, "total_due": x.total_due, "due_on": x.due_on, "status": x.status,
            "lines": x.lines, "paid_amount": x.paid_amount, "paid_on": x.paid_on, "method": x.method,
            "reference": x.reference, "submit_note": x.submit_note, "submitted_at": x.submitted_at,
            "received_amount": x.received_amount, "responded_at": x.responded_at,
            "response_note": x.response_note}
