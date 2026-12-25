"""How giving is shown in answers."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..application.gifts import given
from ..application.ports import store
from ..domain import entities as e


def fund(f: e.Fund) -> dict[str, Any]:
    return {"id": f.id, "name": f.name, "code": f.code, "category": f.category, "description": f.description,
            "online": f.online, "on_statements": f.on_statements, "sort_order": f.sort_order, "status": f.status}


def gift(g: e.Gift, *, treasury: bool = False) -> dict[str, Any]:
    f = store().funds.get(g.fund_id)
    out = {"id": g.id, "fund": g.fund_id, "fund_name": f.name if f else "", "amount": g.amount,
           "currency": g.currency, "given_on": g.given_on, "method": g.method, "status": g.status,
           "receipt_number": g.receipt_number, "pledge": g.pledge_id, "anonymous": g.anonymous}
    if treasury:
        out.update({"person": g.person_id, "donor_name": g.donor_name, "reference": g.reference, "note": g.note,
                    "payment": g.payment_id, "sheet": g.sheet_id, "recorded_by": g.recorded_by, "recorded_at": g.recorded_at,
                    "voided_by": g.voided_by, "voided_at": g.voided_at, "void_reason": g.void_reason})
    return out


def pledge(p: e.Pledge) -> dict[str, Any]:
    f = store().funds.get(p.fund_id)
    so_far = given(p)
    return {"id": p.id, "person": p.person_id, "fund": p.fund_id, "fund_name": f.name if f else "",
            "total": p.total, "currency": p.currency, "given": so_far, "left": max(p.total - so_far, Decimal("0.00")),
            "frequency": p.frequency, "instalment": p.instalment, "starts_on": p.starts_on, "ends_on": p.ends_on,
            "status": p.status, "note": p.note, "fulfilled_on": p.fulfilled_on, "cancel_reason": p.cancel_reason}


def statement(s: e.Statement) -> dict[str, Any]:
    return {"id": s.id, "person": s.person_id, "number": s.number, "year": s.year, "currency": s.currency,
            "total": s.total, "lines": s.lines, "status": s.status, "issued_at": s.issued_at,
            "void_reason": s.void_reason}
