"""Billing for a place's administrators (``manage``): its invoices, from draft to paid, the payments made against
them, and what they are owed."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import invoices, paying
from ..application.invoices import FIELDS
from ..application.ports import store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ = "billing.read"
ISSUE = "billing.issue"
PAYMENTS = "billing.payments"
PERMISSIONS = [READ, ISSUE, PAYMENTS]


def _invoice(inv: e.Invoice) -> dict[str, Any]:
    s = store()
    return shapes.invoice(inv, s.instalments.of(inv.id), s.payments.of(inv.id), issuer=True)


@dataclass
class Listing(Page):
    status: str = ""  # draft, issued, partially_paid, paid or void; empty for every one
    customer: UUID | None = None
    source_type: str = ""
    source_id: str = ""


@query("billing.invoice.list", permission=READ, audiences=MANAGE)
def invoice_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's invoices, newest first."""
    return page_of(ctx, lambda before, limit: store().invoices.page(
        ctx.container.id, before, limit, status=data.status, customer=data.customer, source_type=data.source_type,
        source_id=data.source_id), data, shapes.brief)


@dataclass
class Nothing:
    pass


@query("billing.summary", permission=READ, audiences=MANAGE)
def summary(ctx: Context, data: Nothing) -> dict[str, Any]:
    """By currency: what open invoices are owed, what of it is overdue, how many are open, and what came in over
    the last 30 days."""
    return {"currencies": {cur: {k: (shapes.money(v) if k != "open" else v) for k, v in t.items()}
                           for cur, t in paying.summary(ctx).items()}}


@dataclass
class ById:
    id: UUID


@query("billing.invoice.show", permission=READ, audiences=MANAGE)
def invoice_show(ctx: Context, data: ById) -> dict[str, Any]:
    """An invoice with its lines, schedule and payments."""
    return _invoice(invoices.find(ctx, data.id))


@dataclass
class Draft:
    currency: str | None = None  # such as TZS
    lines: list[dict[str, Any]] | None = None  # description, quantity, unit_price, tax_rate (percent), unit
    customer: UUID | None = None  # a person on the platform; they see it among their invoices
    customer_place: UUID | None = None  # or a place, whose staff see and pay it
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    issue_date: date | None = None  # empty: the day it is issued
    due_date: date | None = None  # empty: the issue date
    notes: str | None = None
    terms: str | None = None
    # instalments, in due order: label, due_date, and amount or percent; the last may give neither and takes the
    # rest. Empty: one payment of the whole on the due date.
    schedule: list[dict[str, Any]] | None = None
    source_type: str | None = None  # what it bills, for the package that asked, such as "tourism.booking"
    source_id: str | None = None
    discount: Decimal | None = None  # taken off the subtotal and tax
    discount_note: str | None = None  # what it is, such as "Code SAVE10"


def _given(data: Any) -> dict[str, Any]:
    return {k: getattr(data, k) for k in FIELDS if getattr(data, k) is not None}


@command("billing.invoice.create", permission=ISSUE, audiences=MANAGE)
def invoice_create(ctx: Context, data: Draft) -> dict[str, Any]:
    """Draft an invoice. Its totals come from its lines, less any discount."""
    return _invoice(invoices.create(ctx, _given(data)))


@dataclass(kw_only=True)
class Change(Draft):
    id: UUID


@command("billing.invoice.update", permission=ISSUE, audiences=MANAGE)
def invoice_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a draft. What is not given stays."""
    return _invoice(invoices.update(ctx, data.id, _given(data)))


@command("billing.invoice.delete", permission=ISSUE, audiences=MANAGE)
def invoice_delete(ctx: Context, data: ById) -> dict[str, Any]:
    """Delete a draft. An issued invoice is voided instead."""
    invoices.delete(ctx, data.id)
    return {"deleted": True}


@command("billing.invoice.issue", permission=ISSUE, audiences=MANAGE)
def invoice_issue(ctx: Context, data: ById) -> dict[str, Any]:
    """Issue a draft: it gets its number and schedule, its customer is told, and reminders are planned."""
    return _invoice(invoices.issue(ctx, data.id))


@dataclass
class Void:
    id: UUID
    reason: str


@command("billing.invoice.void", permission=ISSUE, audiences=MANAGE)
def invoice_void(ctx: Context, data: Void) -> dict[str, Any]:
    """Cancel an issued invoice that has no counted payments; its customer is told why."""
    return _invoice(invoices.void(ctx, data.id, data.reason, hand=True))


@command("billing.instalment.waive", permission=PAYMENTS, audiences=MANAGE)
def instalment_waive(ctx: Context, data: ById) -> dict[str, Any]:
    """Forgive what is left of an instalment."""
    return _invoice(invoices.waive(ctx, data.id))


@dataclass
class Received:
    invoice: UUID
    method: str  # bank_transfer, cash, mobile_money, cheque, card_terminal or other
    amount: str | None = None  # empty: the whole balance
    instalment: UUID | None = None  # the instalment it pays first
    reference: str = ""  # such as the bank's transaction number
    note: str = ""
    payer_name: str = ""
    received_at: datetime | None = None  # empty: now


@command("billing.payment.record", permission=PAYMENTS, audiences=MANAGE)
def payment_record(ctx: Context, data: Received) -> dict[str, Any]:
    """Record money the place received for an invoice. It counts at once."""
    p = paying.record(ctx, data.invoice, data.amount, data.method, instalment=data.instalment,
                      reference=data.reference, note=data.note, payer_name=data.payer_name,
                      received_at=data.received_at)
    return _invoice(invoices.find(ctx, p.invoice_id))


@command("billing.payment.confirm", permission=PAYMENTS, audiences=MANAGE)
def payment_confirm(ctx: Context, data: ById) -> dict[str, Any]:
    """The money a customer said they paid has arrived: it counts from now."""
    return _invoice(invoices.find(ctx, paying.confirm(ctx, data.id).invoice_id))


@command("billing.payment.verify", permission=PAYMENTS, audiences=MANAGE)
def payment_verify(ctx: Context, data: ById) -> dict[str, Any]:
    """Checked a received payment a second time."""
    return _invoice(invoices.find(ctx, paying.verify(ctx, data.id).invoice_id))


@command("billing.payment.reconcile", permission=PAYMENTS, audiences=MANAGE)
def payment_reconcile(ctx: Context, data: ById) -> dict[str, Any]:
    """Matched a payment against the place's own statement."""
    return _invoice(invoices.find(ctx, paying.reconcile(ctx, data.id).invoice_id))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("billing.payment.cancel", permission=PAYMENTS, audiences=MANAGE)
def payment_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """A payment that did not happen, such as one reported by mistake or recorded twice."""
    return _invoice(invoices.find(ctx, paying.cancel(ctx, data.id, data.reason).invoice_id))


OPERATIONS = [invoice_list, summary, invoice_show, invoice_create, invoice_update, invoice_delete, invoice_issue,
              invoice_void, instalment_waive, payment_record, payment_confirm, payment_verify, payment_reconcile,
              payment_cancel]
