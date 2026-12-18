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
    "unit_price", "tax_rate"}]), ``customer`` (a person) or ``customer_name``, ``due_date``, ``notes``,
    ``source_type`` and ``source_id``. The place needs billing's licence."""
    inv = invoices.create(there, {k: v for k, v in given.items() if k in invoices.FIELDS})
    return _out(invoices.issue(there, inv.id))


def void(there: Context, invoice_id: UUID, reason: str) -> bool:
    """Call an unpaid invoice off; answers False when it cannot be (already void, or something was paid)."""
    try:
        invoices.void(there, invoice_id, reason)
    except Conflict:
        return False
    return True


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
