"""Reminders, as jobs planned when an invoice is issued: a few days before an instalment is due (the place's
``billing.remind_days``), and once the day after it was due. Each does nothing if the instalment was settled, or the
invoice voided, meanwhile."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from . import events as ev
from .ports import now, store, today


def _open(instalment_id: UUID) -> tuple[e.Invoice, e.Instalment] | None:
    s = store()
    i = s.instalments.get(instalment_id)
    inv = s.invoices.get(i.invoice_id) if i is not None else None
    if inv is None or not inv.is_open or i.outstanding <= 0:
        return None
    return inv, i


def remind(ctx: Context, instalment_id: UUID) -> str:
    found = _open(instalment_id)
    if found is None:
        return "settled"
    inv, i = found
    if i.reminded_at is not None:
        return "done"
    i.reminded_at = now()
    store().instalments.save(i)
    ctx.emit(ev.InstalmentDueSoon(instalment=i.id, invoice=inv.id, container=inv.container_id, number=inv.number,
                                  label=i.label, due_date=i.due_date.isoformat(), outstanding=str(i.outstanding),
                                  currency=inv.currency, customer=inv.customer_id))
    return "reminded"


def overdue(ctx: Context, instalment_id: UUID) -> str:
    found = _open(instalment_id)
    if found is None:
        return "settled"
    inv, i = found
    if i.overdue_at is not None:
        return "done"
    if i.due_date >= today(ctx):
        return "not_due"  # its due date moved later
    i.overdue_at = now()
    store().instalments.save(i)
    ctx.emit(ev.InstalmentOverdue(instalment=i.id, invoice=inv.id, container=inv.container_id, number=inv.number,
                                  label=i.label, due_date=i.due_date.isoformat(), outstanding=str(i.outstanding),
                                  currency=inv.currency, customer=inv.customer_id, issuer=inv.created_by))
    return "told"
