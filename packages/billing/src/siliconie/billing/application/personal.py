"""A person's invoices and payments, for the kernel's personal data requests. Invoices are the place's accounting
records and are kept; erasing takes the person's name and contact details off them, and their name off payments."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .ports import store


def export(ctx: Any, person: UUID) -> dict[str, Any]:
    s = store()
    return {
        "invoices": [{"invoice": i.id, "number": i.number, "place": i.container_id, "status": i.status,
                      "total": str(i.total), "currency": i.currency, "name": i.customer_name,
                      "email": i.customer_email, "phone": i.customer_phone, "issued_at": i.issued_at}
                     for i in s.invoices.all_of(person) if i.status != "draft"],
        "payments": [{"payment": p.id, "invoice": p.invoice_id, "amount": str(p.amount), "currency": p.currency,
                      "method": p.method, "status": p.status, "reference": p.reference, "at": p.created_at}
                     for p in s.payments.all_by(person)],
    }


def erase(ctx: Any, person: UUID) -> int:
    s = store()
    gone = 0
    for inv in s.invoices.all_of(person):
        inv.customer_id, inv.customer_name, inv.customer_email, inv.customer_phone = None, "", "", ""
        s.invoices.save(inv)
        gone += 1
    for p in s.payments.all_by(person):
        p.payer_id, p.payer_name = None, ""
        s.payments.save(p)
        gone += 1
    return gone
