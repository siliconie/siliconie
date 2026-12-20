"""Billing for other packages, such as one that sells: bill a person for something, and hear
``billing.invoice.paid`` (with your ``source_type`` and ``source_id``) once it is paid.

    from siliconie.billing.interface import api as billing

    found = billing.bill(there, {"customer": buyer, "currency": "TZS", "lines": [...],
                                 "source_type": "commerce.order", "source_id": str(order_id)})
    found["token"]                      # the link anyone may pay it by: the apps' /invoice/<token>
    billing.void(there, found["id"], "The order was cancelled.")
    billing.refund(there, found["id"], Decimal("5000"), "Refund")  # back through the payments that paid it
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context

from ..application import invoices, paying
from ..application.ports import store
from ..domain import entities as e
from . import shapes


def _out(inv: Any) -> dict[str, Any]:
    return {**shapes.brief(inv), "token": inv.token, "source_type": inv.source_type, "source_id": inv.source_id}


def bill(there: Context, given: dict[str, Any]) -> dict[str, Any]:
    """Make and issue an invoice in the place in ``there``: ``currency``, ``lines`` ([{"description", "quantity",
    "unit_price", "tax_rate"}]), ``customer`` (a person), ``customer_place`` or ``customer_name``, ``due_date``,
    ``notes``, ``source_type`` and ``source_id``. The place needs billing's licence.

    With ``managed``, you keep its payments: staff record and undo none by hand in billing. Tell it of money paid
    elsewhere with ``settle``, and hear of money paid online through ``billing.payment.changed``."""
    inv = invoices.create(there, {k: v for k, v in given.items() if k in invoices.FIELDS},
                          managed=bool(given.get("managed")))
    return _out(invoices.issue(there, inv.id))


def void(there: Context, invoice_id: UUID, reason: str) -> bool:
    """Call an unpaid invoice off; answers False when it cannot be (already void, or something was paid)."""
    try:
        invoices.void(there, invoice_id, reason)
    except Conflict:
        return False
    return True


def settle(there: Context, invoice_id: UUID, amount: Decimal, method: str, *, reference: str = "", note: str = "",
           received_at: datetime | None = None) -> UUID:
    """Count money paid elsewhere on a managed invoice of the place in ``there``; refused while an online payment
    waits. Answers the payment's id, which ``unsettle`` takes back."""
    return paying.settle(there, invoice_id, amount, method, reference=reference, note=note,
                         received_at=received_at).id


def unsettle(there: Context, payment_id: UUID, reason: str) -> None:
    paying.unsettle(there, payment_id, reason)


def methods(there: Context, currency: str) -> list[str]:
    """How an invoice of the place can be paid online now, such as ``["mobile_money"]``; maybe not at all."""
    return paying.methods(there, currency)


def pay(there: Context, invoice_id: UUID, phone: str, *, person: UUID | None, amount: Any = None, network: str = "",
        method: str = "", name: str = "", payer: dict[str, str] | None = None, return_url: str = "") -> dict[str, Any]:
    """Pay a managed invoice online, one payment at a time when it is to a place. Check first that ``person`` may.
    Answers the payment, with a card's ``next_url``."""
    p, next_url = paying.pay_managed(there, invoice_id, phone, person=person, amount=amount, network=network,
                                     method=method, name=name, payer=payer, return_url=return_url)
    return {**shapes.payment(p), "next_url": next_url or None}


def payment(there: Context, invoice_id: UUID, payment_id: UUID) -> dict[str, Any]:
    """How a payment of a managed invoice went."""
    return shapes.payment(paying.managed_status(there, invoice_id, payment_id))


def waiting(invoice_id: UUID) -> bool:
    """Whether a payment started for the invoice has not ended yet."""
    return paying.waiting(invoice_id)


def waiting_for_others(invoice_id: UUID) -> bool:
    """Whether a Pay For Me request is still collecting for the invoice."""
    return any(p.method == e.PAY_FOR_ME and p.status == e.INITIATED for p in store().payments.of(invoice_id))


def invoice(invoice_id: UUID) -> dict[str, Any] | None:
    found = store().invoices.get(invoice_id)
    return None if found is None else _out(found)


def refundable(there: Context, invoice_id: UUID) -> Decimal:
    """What may still be sent back of what was paid online on an invoice of the place in ``there``."""
    return paying.refundable(there, invoice_id)


def refund(there: Context, invoice_id: UUID, amount: Decimal, description: str) -> list[dict[str, Any]]:
    """Send back up to ``amount`` of what was paid online on an invoice, through the payments that took it. Answers
    each refund started (``id``, ``amount``, ``status``: sent, succeeded or failed); its end comes as the payments
    package's ``payments.payment.succeeded`` or ``.failed`` event, with ``kind`` refund."""
    return paying.refund(there, invoice_id, amount, description)
