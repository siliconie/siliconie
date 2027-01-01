"""Payments against invoices.

The place records money it received (``received``), or a customer reports a payment they made, such as a bank
transfer (``reported``), which the place then confirms. Paying online asks the payments package to collect the
amount in the invoice's place, with the purpose ``billing.payment`` and the billing payment's id as reference;
it starts ``initiated`` and becomes ``verified`` or ``failed`` as the payment does. Asking others to pay opens
a Pay For Me request with PayLink, which works the same way: the payment waits until the request is paid or closes.
Only counted payments
(received, verified, reconciled) lower what is owed.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id, on
from siliconie.kernel.isolation import system_context
from siliconie.paylink.interface import api as paylink
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import MOBILE_MONEY

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from . import invoices
from .ports import entitled, now, refusals, require_entitled, store, today

PURPOSE = "billing.payment"
PAY = "billing.public.pay"
PFM = "billing.invoice"  # Pay For Me requests for invoices; the reference is the waiting payment's id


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
                               failure=p.failure, source_type=inv.source_type, source_id=inv.source_id,
                               payer=p.payer_id))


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
    invoices.by_hand(inv)
    if method in e.BY_LINK:
        raise Conflict(code="online_is_paid_online")
    p = _new(inv, value, method, e.RECEIVED, instalment=instalment, reference=reference, note=note,
             payer_name=payer_name, recorded_by=ctx.actor.id, received_at=received_at or now())
    invoices.recompute(ctx, inv)
    _announce(ctx, inv, p, "")
    return p


def report(ctx: Context, invoice_id: UUID, value: Any, method: str, *, instalment: UUID | None = None,
           reference: str = "", note: str = "", for_place: bool = False) -> e.Payment:
    """The customer says they paid, such as by bank transfer. It does not count until the place confirms it.
    ``for_place``: the customer is the place in ``ctx``, not the caller as themself."""
    inv = (invoices.of_ours if for_place else invoices.of_mine)(ctx, invoice_id)
    invoices.by_hand(inv)
    if method in e.BY_LINK:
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


def settle(ctx: Context, invoice_id: UUID, value: Any, method: str, *, reference: str = "", note: str = "",
           received_at: datetime | None = None) -> e.Payment:
    """The package a managed invoice bills for learned of a payment made elsewhere: it counts at once."""
    _managed(ctx, invoice_id)
    inv = store().invoices.locked(invoice_id)
    _none_waiting(inv)
    p = _new(inv, value, method, e.RECEIVED, instalment=None, reference=reference, note=note,
             payer_name=inv.customer_name, recorded_by=ctx.actor.id, received_at=received_at or now())
    invoices.recompute(ctx, inv)
    _announce(ctx, inv, p, "")
    return p


def unsettle(ctx: Context, payment_id: UUID, reason: str) -> e.Payment:
    """Take back one ``settle`` made."""
    return _move(ctx, payment_id, e.CANCELLED, failure=reason[:500])


def waiting(invoice_id: UUID) -> bool:
    """Whether a payment started for the invoice may still end. One its provider never answered for is given up on,
    though an answer that comes after all still counts."""
    for p in store().payments.of(invoice_id):
        if p.status == e.INITIATED:
            with system_context(p.container_id) as there:
                found = payments.payment(there, p.payment_id) if p.payment_id else None
            if found is None or found["status"] != "expired":
                return True
    return False


def _none_waiting(inv: e.Invoice) -> None:
    """Between places, one payment at a time: two people of the same office must not both pay the whole of it."""
    if waiting(inv.id):
        raise Conflict(code="payment_waiting")


def _hand(payment_id: UUID) -> None:
    p = store().payments.get(payment_id)
    inv = store().invoices.get(p.invoice_id) if p is not None else None
    if inv is not None:
        invoices.by_hand(inv)


def confirm(ctx: Context, payment_id: UUID) -> e.Payment:
    """The place received a payment the customer reported."""
    _hand(payment_id)
    return _move(ctx, payment_id, e.RECEIVED, received_at=now(), recorded_by=ctx.actor.id)


def verify(ctx: Context, payment_id: UUID) -> e.Payment:
    """Checked a second time, such as against the bank's notice."""
    _hand(payment_id)
    return _move(ctx, payment_id, e.VERIFIED, verified_by=ctx.actor.id, verified_at=now())


def reconcile(ctx: Context, payment_id: UUID) -> e.Payment:
    """Matched against the place's own statement."""
    _hand(payment_id)
    return _move(ctx, payment_id, e.RECONCILED, reconciled_at=now())


def cancel(ctx: Context, payment_id: UUID, reason: str) -> e.Payment:
    """A payment that did not happen, such as one reported by mistake, or recorded twice."""
    _hand(payment_id)
    with refusals():
        why = rules.text(reason, "reason", 500, required=True)
    return _move(ctx, payment_id, e.CANCELLED, failure=why)


def pay_online(token: str, phone: str, *, amount: Any = None, instalment: UUID | None = None, network: str = "",
               method: str = "", name: str = "", payer: dict[str, str] | None = None, return_url: str = "",
               person: UUID | None = None) -> tuple[e.Payment, str]:
    """Pay an invoice by mobile money or card, from its link. Answers the payment and, for a card, the provider's
    page to pay on. ``phone`` is the mobile number that pays, or for a card the payer's email or phone."""
    return _pay(invoices.by_token(token), phone, amount=amount, instalment=instalment, network=network, method=method,
                name=name, payer=payer, return_url=return_url, person=person)


def pay_ours(ctx: Context, invoice_id: UUID, phone: str, **given: Any) -> tuple[e.Payment, str]:
    """Pay, as ``pay_online`` does, an invoice the place in ``ctx`` was sent."""
    inv = invoices.of_ours(ctx, invoice_id)
    invoices.by_hand(inv)
    return _pay(inv, phone, person=ctx.actor.id, **given)


def pay_managed(there: Context, invoice_id: UUID, phone: str, **given: Any) -> tuple[e.Payment, str]:
    """Pay a managed invoice of the place in ``there``, for the package that keeps its payments."""
    return _pay(_managed(there, invoice_id), phone, **given)


def managed_status(there: Context, invoice_id: UUID, payment_id: UUID) -> e.Payment:
    return _status(_managed(there, invoice_id), payment_id)


def _managed(there: Context, invoice_id: UUID) -> e.Invoice:
    inv = store().invoices.get(invoice_id)
    if inv is None or inv.container_id != there.container.id or not inv.managed:
        raise NotFound(code="invoice_not_found")
    return inv


def methods(there: Context, currency: str) -> list[str]:
    """How an invoice of the place can be paid online; empty without a licence or a provider set up."""
    return payments.methods(there, currency) if entitled(there, PAY) else []


def card_fields(there: Context, currency: str) -> list[str]:
    """What a card payment of an invoice here needs from the payer beyond an email and a name."""
    return payments.card_fields(there, currency, PURPOSE)


def _pay(inv: e.Invoice, phone: str, *, person: UUID | None, amount: Any = None, instalment: UUID | None = None,
         network: str = "", method: str = "", name: str = "", payer: dict[str, str] | None = None,
         return_url: str = "") -> tuple[e.Payment, str]:
    if method == "wallet":  # paid from the signed-in person's wallet: no number to give
        phone = "wallet"
    if not phone:
        raise Conflict(code="payer_account_required")
    with system_context(inv.container_id) as there:
        require_entitled(there, PAY)
        inv = store().invoices.locked(inv.id)
        if inv.customer_place is not None:
            _none_waiting(inv)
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
    return _status(invoices.by_token(token), payment_id)


def our_status(ctx: Context, invoice_id: UUID, payment_id: UUID) -> e.Payment:
    return _status(invoices.of_ours(ctx, invoice_id), payment_id)


def _status(inv: e.Invoice, payment_id: UUID) -> e.Payment:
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


# -- Giving back what was paid online ------------------------------------------

def _online(there: Context, invoice_id: UUID) -> list[tuple[e.Payment, Decimal]]:
    """The invoice's counted online payments, newest first, with what each may still give back."""
    out = []
    for p in reversed(store().payments.of(invoice_id)):
        if p.method != e.ONLINE or not p.counted or p.payment_id is None:
            continue
        found = payments.payment(there, p.payment_id) or {}
        left = Decimal(str(found.get("refundable") or "0"))
        if left > 0:
            out.append((p, left))
    return out


def refunded(container_id: UUID, paid: list[e.Payment]) -> dict[UUID, Decimal]:
    """What went back (refunds that went through) of each online payment among ``paid``, by its id; others are
    left out."""
    out: dict[UUID, Decimal] = {}
    with system_context(container_id) as there:
        for p in paid:
            if p.method == e.ONLINE and p.payment_id is not None:
                found = payments.payment(there, p.payment_id) or {}
                back = Decimal(str(found.get("refunded") or "0"))
                if back > 0:
                    out[p.id] = back
    return out


def refundable(there: Context, invoice_id: UUID) -> Decimal:
    """What may still be sent back of what was paid online on an invoice (by hand it cannot be)."""
    return sum((left for _p, left in _online(there, invoice_id)), Decimal("0"))


def refund(there: Context, invoice_id: UUID, amount: Decimal, description: str) -> list[dict[str, Any]]:
    """Send back up to ``amount`` of what was paid online on an invoice, through the payments that took it, newest
    first. Answers each refund the payments package started (its id, amount and status); ask ``refundable`` first,
    as nothing is sent past it."""
    left, out = amount, []
    for p, can in _online(there, invoice_id):
        part = min(left, can)
        if part <= 0:
            break
        out.append(payments.refund(there, p.payment_id, part, description))
        left -= part
    return out


# -- Pay For Me -----------------------------------------------------------------

def ask_others(token: str, person: UUID, *, amount: Any = None, instalment: UUID | None = None,
               message: str = "") -> tuple[e.Payment, dict[str, Any]]:
    """Ask others to pay an invoice, or part of it, with a Pay For Me request. The invoice shows a waiting payment
    until the request is paid, when it counts, or closes without its goal, when it fails. Answers the payment and
    the request: its slug and the address to share."""
    inv = invoices.by_token(token)
    if inv.customer_place is not None:
        raise Conflict(code="invoice_to_a_place")
    with system_context(inv.container_id) as there:
        require_entitled(there, PAY)
        inv = store().invoices.locked(inv.id)
        p = _new(inv, amount, e.PAY_FOR_ME, e.INITIATED, instalment=instalment, payer_name=inv.customer_name,
                 payer=person)
        title = f"Invoice {inv.number}"[:120]
        req = paylink.ask(there, person, PFM, str(p.id), title=title, amount=p.amount, currency=inv.currency,
                          message=message)
        p.reference = str(req["slug"])[:120]
        store().payments.save(p)
        _announce(there, inv, p, "")
    return store().payments.get(p.id), req


def give_up(ctx: Context, payment_id: UUID, why: str) -> e.Payment:
    """A waiting Pay For Me payment fails because what it paid for is gone."""
    return _move(ctx, payment_id, e.FAILED, failure=why)


def _asked(event: Any) -> e.Payment | None:
    if getattr(event, "purpose", "") != PFM:
        return None
    try:
        p = store().payments.get(UUID(event.reference))
    except ValueError:
        return None
    return p if p is not None and p.status == e.INITIATED else None


@on("paylink.request.funded")
def request_funded(ctx: Context, event: Any) -> None:
    """What the request collected is the place's: it counts on the invoice, even past what was still owed."""
    p = _asked(event)
    if p is not None:
        with system_context(p.container_id) as there:
            _move(there, p.id, e.VERIFIED, amount=Decimal(event.amount), received_at=now(), verified_at=now())


@on("paylink.request.closed")
def request_closed(ctx: Context, event: Any) -> None:
    """The request expired or was called off: its contributors are refunded, and the invoice is still owed."""
    p = _asked(event)
    if p is not None:
        with system_context(p.container_id) as there:
            why = "The Pay For Me request expired." if event.state == "expired" else \
                "The Pay For Me request was called off."
            _move(there, p.id, e.FAILED, failure=why)


LISTENERS = [payment_succeeded, payment_failed, request_funded, request_closed]


def summary(ctx: Context) -> dict[str, Any]:
    """By currency: what open invoices are owed and what of it is overdue, and what came in over 30 days."""
    from datetime import timedelta

    day = today(ctx)
    owed = store().invoices.totals(ctx.container.id, day)
    came = store().payments.counted_since(ctx.container.id, day - timedelta(days=30))
    out: dict[str, Any] = {}
    for cur in sorted(set(owed) | set(came)):
        o = owed.get(cur, {})
        out[cur] = {"outstanding": o.get("outstanding", Decimal(0)), "overdue": o.get("overdue", Decimal(0)),
                    "open": o.get("open", 0), "received_30_days": came.get(cur, Decimal(0))}
    return out
