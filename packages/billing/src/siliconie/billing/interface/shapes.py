"""How billing's records are shown."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from siliconie.identity.interface import api as identity

from ..application import paying
from ..domain import entities as e


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def instalment(i: e.Instalment) -> dict[str, Any]:
    return {"id": i.id, "seq": i.seq, "label": i.label, "due_date": i.due_date, "amount": money(i.amount),
            "paid": money(i.paid), "outstanding": money(i.outstanding), "status": i.status}


def payment(p: e.Payment, *, issuer: bool = False, refunded: Decimal | None = None) -> dict[str, Any]:
    out = {"id": p.id, "invoice": p.invoice_id, "instalment": p.instalment_id, "amount": money(p.amount),
           "currency": p.currency, "method": p.method, "status": p.status, "counted": p.counted,
           "reference": p.reference, "payer_name": p.payer_name, "received_at": p.received_at,
           "failure": p.failure, "created_at": p.created_at, "refunded": money(refunded or Decimal("0"))}
    if issuer:
        out.update({"note": p.note, "payer": p.payer_id, "recorded_by": p.recorded_by,
                    "verified_by": p.verified_by, "verified_at": p.verified_at, "reconciled_at": p.reconciled_at,
                    "payment": p.payment_id})
    return out


def brief(inv: e.Invoice) -> dict[str, Any]:
    return {"id": inv.id, "place": inv.container_id, "number": inv.number, "status": inv.status,
            "currency": inv.currency, "total": money(inv.total), "amount_paid": money(inv.amount_paid),
            "balance": money(inv.balance), "customer": inv.customer_id,
            "customer_place": inv.customer_place, "customer_name": inv.customer_name,
            "issue_date": inv.issue_date, "due_date": inv.due_date, "created_at": inv.created_at}


def issued_by(inv: e.Invoice) -> dict[str, Any]:
    from siliconie.container.interface import api as containers

    place = containers.container_of(inv.container_id)
    return {"id": inv.container_id, "name": place.name if place else ""}


def invoice(inv: e.Invoice, instalments: list[e.Instalment], payments: list[e.Payment], *,
            issuer: bool = False) -> dict[str, Any]:
    """An invoice with its lines, schedule and payments. The place sees everything (``issuer``); a customer and
    anyone with its link see what it bills and what was paid."""
    shown = payments if issuer else [p for p in payments if p.status not in (e.CANCELLED,)]
    back = paying.refunded(inv.container_id, shown)  # sent back online, such as when an order was called off
    out = {**brief(inv), "from": issued_by(inv), "lines": inv.lines, "subtotal": money(inv.subtotal),
           "tax_total": money(inv.tax_total), "discount": money(inv.discount),
           "discount_note": inv.discount_note, "waived": money(inv.waived), "customer_email": inv.customer_email,
           "customer_phone": inv.customer_phone, "notes": inv.notes, "terms": inv.terms,
           "instalments": [instalment(i) for i in instalments],
           "payments": [payment(p, issuer=issuer, refunded=back.get(p.id)) for p in shown],
           "managed": inv.managed, "refunded": money(sum(back.values(), Decimal("0"))),
           "issued_at": inv.issued_at, "paid_at": inv.paid_at, "voided_at": inv.voided_at,
           "void_reason": inv.void_reason}
    if issuer:
        made = identity.actor(inv.created_by)
        out.update({"schedule": inv.schedule, "source_type": inv.source_type, "source_id": inv.source_id,
                    "token": inv.token or None, "created_by": {"id": inv.created_by,
                                                               "name": made.display_name if made else ""},
                    "updated_at": inv.updated_at})
    else:
        out["token"] = inv.token or None
    return out
