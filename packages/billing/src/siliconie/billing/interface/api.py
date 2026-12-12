"""Billing for other packages, such as one that sells: bill a person for something, and hear
``billing.invoice.paid`` (with your ``source_type`` and ``source_id``) once it is paid.

    from siliconie.billing.interface import api as billing

    found = billing.bill(there, {"customer": buyer, "currency": "TZS", "lines": [...],
                                 "source_type": "commerce.order", "source_id": str(order_id)})
    found["token"]                      # the link anyone may pay it by: the apps' /invoice/<token>
    billing.void(there, found["id"], "The order was cancelled.")
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context

from ..application import invoices
from ..application.ports import store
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


def invoice(invoice_id: UUID) -> dict[str, Any] | None:
    found = store().invoices.get(invoice_id)
    return None if found is None else _out(found)
