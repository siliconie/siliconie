"""How credit's records are shown in answers. Amounts are decimals written as text, such as "2000.00"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain import entities as e
from ..domain import rules

USED = {e.FINE: "fine", e.NEAR: "near", e.FULL: "full"}


def money(value: Any) -> str:
    return str(Decimal(value).quantize(rules.CENT))


def account(c: e.Customer, currency: str) -> dict[str, Any]:
    """What both the place and the customer may see."""
    return {"id": c.id, "name": c.name, "balance": money(c.balance), "limit": money(c.limit),
            "available": money(c.available), "currency": currency, "used": USED[rules.used(c.balance, c.limit)],
            "frozen": c.frozen, "owing_since": c.owing_since, "charged_at": c.charged_at, "paid_at": c.paid_at}


def customer(c: e.Customer, currency: str) -> dict[str, Any]:
    return {**account(c, currency), "phone": c.phone, "email": c.email, "notes": c.notes, "person": c.person_id,
            "closed": c.closed, "created_by": c.created_by, "created_at": c.created_at, "updated_at": c.updated_at}


def line(m: e.Movement) -> dict[str, Any]:
    """One line of the customer's own statement."""
    return {"id": m.id, "kind": m.kind, "delta": money(m.delta), "balance": money(m.balance), "note": m.note,
            "method": m.method, "undoes": m.undoes, "undone_by": m.undone_by, "created_at": m.created_at}


def movement(m: e.Movement) -> dict[str, Any]:
    return {**line(m), "customer": m.customer_id, "source": m.source, "reference": m.reference, "entry": m.entry_id,
            "payment": m.payment_id, "created_by": m.created_by}


def repayment(r: e.Repayment) -> dict[str, Any]:
    return {"id": r.id, "customer": r.customer_id, "amount": money(r.amount), "currency": r.currency,
            "status": r.status, "failure": r.failure, "created_at": r.created_at}
