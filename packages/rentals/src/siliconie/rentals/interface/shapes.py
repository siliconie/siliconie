"""How rentals are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import leasing
from ..application.ports import store
from ..domain import entities as e


def property_(p: e.Property) -> dict[str, Any]:
    units = store().units.of(p.container_id, property=p.id)
    return {"id": p.id, "name": p.name, "kind": p.kind, "address": p.address, "note": p.note, "status": p.status,
            "units": len(units), "let": sum(1 for u in units if u.status == e.OCCUPIED)}


def unit(u: e.Unit) -> dict[str, Any]:
    return {"id": u.id, "property": u.property_id, "name": u.name, "rent": u.rent, "deposit": u.deposit,
            "bedrooms": u.bedrooms, "note": u.note, "status": u.status}


def charge(c: e.Charge) -> dict[str, Any]:
    return {"id": c.id, "lease": c.lease_id, "kind": c.kind, "period": c.period, "amount": c.amount,
            "due_on": c.due_on, "description": c.description, "invoice": c.invoice_id,
            "invoice_token": c.invoice_token, "status": c.status}


def lease(x: e.Lease, *, full: bool = False) -> dict[str, Any]:
    u = store().units.get(x.unit_id)
    p = store().properties.get(u.property_id) if u else None
    out = {"id": x.id, "unit": x.unit_id, "unit_name": u.name if u else "", "property": p.id if p else None,
           "property_name": p.name if p else "", "starts_on": x.starts_on, "ends_on": x.ends_on, "rent": x.rent,
           "currency": x.currency, "deposit": x.deposit, "due_day": x.due_day, "tenant": x.tenant_id,
           "tenant_name": x.tenant_name, "tenant_phone": x.tenant_phone, "tenant_email": x.tenant_email,
           "status": x.status, "ended_on": x.ended_on, "deposit_kept": x.deposit_kept,
           "deposit_returned": x.deposit_returned, "end_note": x.end_note, **leasing.balance(x)}
    if full:
        out["charges"] = [charge(c) for c in store().charges.of(x.id)]
    return out
