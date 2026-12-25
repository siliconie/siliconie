"""Remittances (``manage``). A receiving place sets rules and answers what comes in; a sending place sees what it
owes, prepares, recalculates, submits and cancels its remittances."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import working
from ..application.ports import bases, places, refusals, store
from ..domain import rules as r

MANAGE = ["manage"]
READ, RULES, SEND, ANSWER = "remittances.read", "remittances.rules", "remittances.send", "remittances.answer"
PERMISSIONS = [READ, RULES, SEND, ANSWER]


def _rule(x: Any) -> dict[str, Any]:
    return {"id": x.id, "name": x.name, "basis": x.basis, "basis_value": x.basis_value, "percent": x.percent,
            "effective_from": x.effective_from, "effective_to": x.effective_to, "applies_to": x.applies_to,
            "due_days": x.due_days, "active": x.active, "note": x.note}


def _many(items: list[Any]) -> list[dict[str, Any]]:
    names = places().names(list({p for x in items for p in (x.container_id, x.recipient_id)}))
    return [working.shape(x, names) for x in items]


@dataclass
class Nothing:
    pass


@query("remittances.bases", permission=RULES, audiences=MANAGE)
def basis_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """What rules can read income from, and the values each offers."""
    return {"items": [{"key": b.key, "label": str(b.label), "values": b.values()} for b in bases()]}


@query("remittances.rule.list", permission=READ, audiences=MANAGE)
def rule_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [_rule(x) for x in store().rules.of([ctx.container.id])]}


@dataclass
class RuleSet:
    id: UUID | None = None  # none: a new rule
    name: str | None = None
    basis: str | None = None  # such as giving.category
    basis_value: str | None = None  # such as tithe
    percent: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    applies_to: str | None = None  # children (just below) or descendants (all below)
    due_days: int | None = None  # days after the month ends
    active: bool | None = None
    note: str | None = None


@command("remittances.rule.set", permission=RULES, audiences=MANAGE)
def rule_set(ctx: Context, data: RuleSet) -> dict[str, Any]:
    """A rule for the places below this one, such as 10% of their tithes."""
    given = {k: getattr(data, k) for k in working.RULE_FIELDS if getattr(data, k) is not None}
    if data.effective_to is None and data.id is not None:
        given.pop("effective_to", None)
    with refusals():
        return _rule(working.set_rule(ctx, data.id, given))


@dataclass
class Month:
    month: str  # such as 2026-11


@query("remittances.owed", permission=SEND, audiences=MANAGE)
def owed(ctx: Context, data: Month) -> dict[str, Any]:
    """What this place owes each place above for a month, worked out from its income now."""
    with refusals():
        return {"items": working.owed(ctx, data.month)}


@dataclass
class Prepare:
    recipient: UUID
    month: str


@command("remittances.remittance.prepare", permission=SEND, audiences=MANAGE)
def prepare(ctx: Context, data: Prepare) -> dict[str, Any]:
    with refusals():
        return working.shape(working.prepare(ctx, data.recipient, data.month))


@dataclass
class One:
    id: UUID


@command("remittances.remittance.recalculate", permission=SEND, audiences=MANAGE)
def recalculate(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return working.shape(working.recalculate(ctx, data.id))


@dataclass
class Submit:
    id: UUID
    paid_amount: str | None = None  # none: what is due
    paid_on: date | None = None
    method: str = "bank_transfer"  # cash, mobile_money, bank_transfer, cheque or other
    reference: str = ""
    note: str = ""


@command("remittances.remittance.submit", permission=SEND, audiences=MANAGE)
def submit(ctx: Context, data: Submit) -> dict[str, Any]:
    """Record that it was paid; the place above then confirms or disputes it."""
    with refusals():
        return working.shape(working.submit(ctx, data.id, {k: v for k, v in vars(data).items() if v is not None}))


@command("remittances.remittance.cancel", permission=SEND, audiences=MANAGE)
def cancel(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return working.shape(working.cancel(ctx, data.id))


@dataclass
class Listing:
    month: str = ""
    status: str = ""


@query("remittances.sent", permission=READ, audiences=MANAGE)
def sent(ctx: Context, data: Listing) -> dict[str, Any]:
    with refusals():
        month = r.month(data.month) if data.month else None
        return {"items": _many(store().remittances.sent(ctx.container.id, month=month, status=data.status))}


@query("remittances.received", permission=READ, audiences=MANAGE)
def received(ctx: Context, data: Listing) -> dict[str, Any]:
    """What the places below sent here."""
    with refusals():
        month = r.month(data.month) if data.month else None
        return {"items": _many(store().remittances.received(ctx.container.id, month=month, status=data.status))}


@dataclass
class Confirm:
    id: UUID
    received_amount: str | None = None  # none: what they said they paid
    note: str = ""


@command("remittances.remittance.confirm", permission=ANSWER, audiences=MANAGE)
def confirm(ctx: Context, data: Confirm) -> dict[str, Any]:
    with refusals():
        return working.shape(working.confirm(ctx, data.id, data.received_amount, data.note))


@dataclass
class Dispute:
    id: UUID
    reason: str


@command("remittances.remittance.dispute", permission=ANSWER, audiences=MANAGE)
def dispute(ctx: Context, data: Dispute) -> dict[str, Any]:
    """Send it back with a reason, to be recalculated and submitted again."""
    with refusals():
        return working.shape(working.dispute(ctx, data.id, data.reason))


OPERATIONS = [basis_list, rule_list, rule_set, owed, prepare, recalculate, submit, cancel, sent, received, confirm,
              dispute]
