"""What places owe each other, and paying it. Packages record what is owed (``owe``) as their work happens;
the place that owes pays the net out, by hand or through payments."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import as_uuid, now, refusals, store

PURPOSE = "settlement.payout"  # payments' purpose for payouts sent through it


def owe(payer: UUID, payee: UUID, amount: Any, currency: str, kind: str, *, source_type: str = "",
        source_id: Any = "", memo: str = "") -> e.Entry | None:
    """Record that ``payer`` owes ``payee``. Once per kind and source: answers None when it was already kept, or
    when a place would owe itself."""
    if payer == payee:
        return None
    with refusals():
        x = e.Entry(id=new_id(), payer=payer, payee=payee, currency=rules.currency(currency),
                    amount=rules.amount(amount), kind=rules.kind(kind),
                    source_type=rules.text(source_type, "source_type", 80),
                    source_id=rules.text(str(source_id or ""), "source_id", 80), memo=rules.text(memo, "memo", 200),
                    created_at=now())
    return x if store().entries.add(x) else None


def withdraw(source_type: str, source_id: Any, kind: str = "") -> int:
    """Take back what a source owes that is not paid out yet (a delivery called off); how many entries went."""
    gone = 0
    for x in store().entries.of_source(source_type, str(source_id)):
        if x.payout_id is None and (not kind or x.kind == kind):
            store().entries.delete(x.id)
            gone += 1
    return gone


def balances(place: UUID) -> list[dict[str, Any]]:
    """Per other place and currency, the net of open entries: positive, the place owes them."""
    found: dict[tuple[UUID, str], list[e.Entry]] = {}
    for x in store().entries.open_of(place):
        other = x.payee if x.payer == place else x.payer
        found.setdefault((other, x.currency), []).append(x)
    return [{"place": other, "currency": cur, "owed": rules.net(xs, place), "entries": len(xs)}
            for (other, cur), xs in sorted(found.items(), key=lambda kv: (str(kv[0][0]), kv[0][1]))]


def pay(ctx: Context, other: Any, currency: str, method: str, *, reference: str = "", note: str = "",
        account: str = "", network: str = "", name: str = "") -> e.Payout:
    """Pay another place everything this place owes it, net, in a currency. Cash, bank or other is recorded as
    paid; mobile money goes through payments to ``account`` and counts once payments says it succeeded."""
    other = as_uuid(other)
    with refusals():
        currency, method = rules.currency(currency), rules.method(method)
        reference, note = rules.text(reference, "reference", 120), rules.text(note, "note", 300)
    entries = store().entries.open_between(ctx.container.id, other, currency)
    owed = rules.net(entries, ctx.container.id)
    if owed <= 0:
        raise Conflict(code="settlement_nothing_owed")
    p = e.Payout(id=new_id(), payer=ctx.container.id, payee=other, currency=currency, amount=owed, method=method,
                 reference=reference, note=note, entries=[x.id for x in entries],
                 created_by=ctx.actor.id if ctx.actor else None, created_at=now())
    store().payouts.add(p)
    store().entries.attach(p.entries, p.id)
    if method == e.MOBILE_MONEY:
        sent = payments.pay_out(ctx, owed, account, purpose=PURPOSE, reference=str(p.id), network=network,
                                name=name, currency=currency, description=f"Settlement {str(p.id)[:8]}")
        p.payment_id = sent["id"]
        store().payouts.save(p)
        if sent.get("status") == "succeeded":
            _paid(ctx, p)
        elif sent.get("status") == "failed":
            _failed(p)
    else:
        _paid(ctx, p)
    return p


def _paid(ctx: Context, p: e.Payout) -> None:
    p.status, p.paid_at = e.PAID, now()
    store().payouts.save(p)
    ctx.emit(ev.PayoutPaid(payout=p.id, payer=p.payer, payee=p.payee, currency=p.currency, amount=str(p.amount)))


def _failed(p: e.Payout) -> None:
    p.status = e.FAILED
    store().payouts.save(p)
    store().entries.attach(p.entries, None)


def get(ctx: Context, payout_id: Any) -> e.Payout:
    try:
        found = store().payouts.get(as_uuid(payout_id))
    except ValueError:
        found = None
    if found is None or ctx.container.id not in (found.payer, found.payee):
        raise NotFound(code="payout_not_found")
    return found


def _of(event: Any) -> e.Payout | None:
    if getattr(event, "purpose", "") != PURPOSE or getattr(event, "kind", "") != "payout":
        return None
    found = store().payouts.by_payment(event.payment)
    return found if found is not None and found.status == e.PENDING else None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    p = _of(event)
    if p is not None:
        with system_context(p.payer) as there:
            _paid(there, p)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    p = _of(event)
    if p is not None:
        _failed(p)


LISTENERS = [payment_succeeded, payment_failed]


def total(entries: list[e.Entry]) -> Decimal:
    return sum((x.amount for x in entries), e.ZERO)
