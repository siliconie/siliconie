"""Payments against invoices.

The place records money it received (``received``), or a customer reports a payment they made, such as a bank
transfer (``reported``), which the place then confirms. Paying online asks the payments package to collect the
amount in the invoice's place, with the purpose ``billing.payment`` and the billing payment's id as reference;
it starts ``initiated`` and becomes ``verified`` or ``failed`` as the payment does. Only counted payments
(received, verified, reconciled) lower what is owed.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import MOBILE_MONEY

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from . import invoices
from .ports import now, refusals, require_entitled, store

PURPOSE = "billing.payment"
PAY = "billing.public.pay"


def _instalment(inv: e.Invoice, instalment_id: UUID | None) -> UUID | None:
    if instalment_id is None:
        return None
    i = store().instalments.get(instalment_id)
    if i is None or i.invoice_id != inv.id:
        raise NotFound(code="instalment_not_found")
    if i.status in (e.PAID, e.WAIVED):
        raise Conflict(code="instalment_settled")
    return i.id


def _announce(ctx: Context, inv: e.Invoice, p: e.Payment, previous: str) -> None:
    ctx.emit(ev.PaymentChanged(payment=p.id, invoice=inv.id, container=inv.container_id, number=inv.number,
                               status=p.status, previous=previous, amount=str(p.amount), currency=p.currency,
                               method=p.method, customer=inv.customer_id, issuer=inv.created_by,
                               failure=p.failure))


def _new(inv: e.Invoice, value: Any, method: str, status: str, *, instalment: UUID | None, reference: Any = "",
         note: Any = "", payer_name: Any = "", payer: UUID | None = None, recorded_by: UUID | None = None,
         received_at: datetime | None = None) -> e.Payment:
    if not inv.is_open:
        raise Conflict(code="invoice_not_open")
    with refusals():
        amount = rules.payable(inv, None if value in (None, "") else rules.amount(value))
        p = e.Payment(id=new_id(), invoice_id=inv.id, container_id=inv.container_id, amount=amount,
                      currency=inv.currency, method=rules.method(method), status=status,
                      instalment_id=_instalment(inv, instalment), reference=rules.text(reference, "reference", 120),
                      note=rules.text(note, "note", 1000), payer_name=rules.text(payer_name, "payer_name", 120),
                      payer_id=payer, recorded_by=recorded_by, received_at=received_at, created_at=now(),
                      updated_at=now())
    store().payments.add(p)
    return p


def record(ctx: Context, invoice_id: UUID, value: Any, method: str, *, instalment: UUID | None = None,
           reference: str = "", note: str = "", payer_name: str = "", received_at: datetime | None = None
           ) -> e.Payment:
    """The place received money for an invoice: it counts at once."""
    s = store()
    inv = s.invoices.locked(invoice_id)
    if inv is None or inv.container_id != ctx.container.id:
        raise NotFound(code="invoice_not_found")
    if method == e.ONLINE:
        raise Conflict(code="online_is_paid_online")
    p = _new(inv, value, method, e.RECEIVED, instalment=instalment, reference=reference, note=note,
             payer_name=payer_name, recorded_by=ctx.actor.id, received_at=received_at or now())
    invoices.recompute(ctx, inv)
    _announce(ctx, inv, p, "")
    return p


def report(ctx: Context, invoice_id: UUID, value: Any, method: str, *, instalment: UUID | None = None,
           reference: str = "", note: str = "") -> e.Payment:
    """The customer says they paid, such as by bank transfer. It does not count until the place confirms it."""
    inv = invoices.of_mine(ctx, invoice_id)
    if method == e.ONLINE:
        raise Conflict(code="online_is_paid_online")
    with system_context(inv.container_id) as there:
        inv = store().invoices.locked(inv.id)
        p = _new(inv, value, method, e.REPORTED, instalment=instalment, reference=reference, note=note,
                 payer_name=inv.customer_name, payer=ctx.actor.id)
        _announce(there, inv, p, "")
    return p


def _move(ctx: Context, payment_id: UUID, status: str, **changes: Any) -> e.Payment:
    s = store()
    p = s.payments.locked(payment_id)
    if p is None or p.container_id != ctx.container.id:
        raise NotFound(code="payment_not_found")
    inv = s.invoices.locked(p.invoice_id)
    with refusals():
        rules.may_move(p, status)
    previous = p.status
    p.status = status
    for key, value in changes.items():
        setattr(p, key, value)
    p.updated_at = now()
    s.payments.save(p)
    invoices.recompute(ctx, inv)
    _announce(ctx, inv, p, previous)
    return p


def confirm(ctx: Context, payment_id: UUID) -> e.Payment:
    """The place received a payment the customer reported."""
    return _move(ctx, payment_id, e.RECEIVED, received_at=now(), recorded_by=ctx.actor.id)


def verify(ctx: Context, payment_id: UUID) -> e.Payment:
    """Checked a second time, such as against the bank's notice."""
    return _move(ctx, payment_id, e.VERIFIED, verified_by=ctx.actor.id, verified_at=now())


def reconcile(ctx: Context, payment_id: UUID) -> e.Payment:
    """Matched against the place's own statement."""
    return _move(ctx, payment_id, e.RECONCILED, reconciled_at=now())


def cancel(ctx: Context, payment_id: UUID, reason: str) -> e.Payment:
    """A payment that did not happen, such as one reported by mistake, or recorded twice."""
    with refusals():
        why = rules.text(reason, "reason", 500, required=True)
    return _move(ctx, payment_id, e.CANCELLED, failure=why)


def pay_online(token: str, phone: str, *, amount: Any = None, instalment: UUID | None = None, network: str = "",
               method: str = "", name: str = "", payer: dict[str, str] | None = None, return_url: str = "",
               person: UUID | None = None) -> tuple[e.Payment, str]:
    """Pay an invoice by mobile money or card, from its link. Answers the payment and, for a card, the provider's
    page to pay on. ``phone`` is the mobile number that pays, or for a card the payer's email or phone."""
    inv = invoices.by_token(token)
    if not phone:
        raise Conflict(code="payer_account_required")
    with system_context(inv.container_id) as there:
        require_entitled(there, PAY)
        inv = store().invoices.locked(inv.id)
        p = _new(inv, amount, e.ONLINE, e.INITIATED, instalment=instalment, payer_name=name or inv.customer_name,
                 payer=person)
        what = f"{inv.number} {inv.customer_name}".strip()[:100]
        paid = payments.collect(there, p.amount, phone, purpose=PURPOSE, reference=str(p.id), network=network,
                                method=method or MOBILE_MONEY, currency=inv.currency, description=what,
                                person=person, payer=payer or None, return_url=return_url)
        p.payment_id = UUID(str(paid["id"]))
        store().payments.save(p)
        _announce(there, inv, p, "")
        _follow(there, p, paid["status"], paid.get("detail") or "")
    return store().payments.get(p.id), str(paid.get("next_url") or "")


def online_status(token: str, payment_id: UUID) -> e.Payment:
    inv = invoices.by_token(token)
    p = store().payments.get(payment_id)
    if p is None or p.invoice_id != inv.id:
        raise NotFound(code="payment_not_found")
    return p


def _follow(ctx: Context, p: e.Payment, status: str, detail: str) -> None:
    if p.status != e.INITIATED or status not in ("succeeded", "failed"):
        return
    if status == "succeeded":
        _move(ctx, p.id, e.VERIFIED, received_at=now(), verified_at=now())
    else:
        _move(ctx, p.id, e.FAILED, failure=detail[:500])


def _of(event: Any) -> e.Payment | None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return None
    try:
        return store().payments.get(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    p = _of(event)
    if p is not None:
        with system_context(p.container_id) as there:
            _follow(there, p, "succeeded", "")


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    p = _of(event)
    if p is not None:
        with system_context(p.container_id) as there:
            found = payments.payment(there, event.payment) or {}
            _follow(there, p, "failed", found.get("detail") or "")


LISTENERS = [payment_succeeded, payment_failed]


def summary(ctx: Context) -> dict[str, Any]:
    """By currency: what open invoices are owed and what of it is overdue, and what came in over 30 days."""
    from datetime import timedelta

    today = now().date()
    owed = store().invoices.totals(ctx.container.id, today)
    came = store().payments.counted_since(ctx.container.id, today - timedelta(days=30))
    out: dict[str, Any] = {}
    for cur in sorted(set(owed) | set(came)):
        o = owed.get(cur, {})
        out[cur] = {"outstanding": o.get("outstanding", Decimal(0)), "overdue": o.get("overdue", Decimal(0)),
                    "open": o.get("open", 0), "received_30_days": came.get(cur, Decimal(0))}
    return out
