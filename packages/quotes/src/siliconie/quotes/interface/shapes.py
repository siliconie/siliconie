"""How quotes and requests are shown."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def ask(x: e.Ask) -> dict[str, Any]:
    return {"id": x.id, "place": x.container_id, "person": x.person_id, "title": x.title, "details": x.details,
            "quantity": x.quantity, "unit": x.unit, "needed_by": x.needed_by, "contact_name": x.contact_name,
            "contact_phone": x.contact_phone, "status": x.status, "closed_reason": x.closed_reason,
            "created_at": x.created_at}


def quote(x: e.Quote) -> dict[str, Any]:
    return {"id": x.id, "place": x.container_id, "number": x.number, "person": x.person_id, "title": x.title,
            "request": x.request_id, "lines": x.lines, "currency": x.currency, "total": x.total,
            "deposit_percent": x.deposit_percent, "deposit": x.deposit, "valid_until": x.valid_until,
            "terms": x.terms, "status": x.status, "deposit_paid": x.deposit_paid,
            "deposit_invoice": x.deposit_invoice, "deposit_token": x.deposit_token,
            "balance_invoice": x.balance_invoice, "balance_token": x.balance_token, "note": x.note,
            "created_at": x.created_at, "sent_at": x.sent_at, "answered_at": x.answered_at}
