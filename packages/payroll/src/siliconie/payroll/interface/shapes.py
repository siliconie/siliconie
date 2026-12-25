"""How payroll's records look to callers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def deduction(d: e.Deduction) -> dict[str, Any]:
    return {"id": str(d.id), "name": d.name, "kind": d.kind, "basis": d.basis, "rate": d.rate, "amount": d.amount,
            "bands": d.bands, "before_tax": d.before_tax, "employer": d.employer, "active": d.active,
            "position": d.position}


def run(r: e.Run) -> dict[str, Any]:
    return {"id": str(r.id), "start_on": r.start_on, "end_on": r.end_on, "pay_on": r.pay_on, "currency": r.currency,
            "status": r.status, "people": [str(p) for p in r.people], "gross": r.gross, "deductions": r.deductions,
            "employer": r.employer, "net": r.net, "prepared_by": str(r.prepared_by) if r.prepared_by else None,
            "approved_by": str(r.approved_by) if r.approved_by else None, "approved_at": r.approved_at,
            "paid_on": r.paid_on, "reference": r.reference, "note": r.note}


def payslip(p: e.Payslip) -> dict[str, Any]:
    return {"id": str(p.id), "run": str(p.run_id), "place": str(p.container_id), "person": str(p.person_id),
            "currency": p.currency, "lines": p.lines, "gross": p.gross, "taxable": p.taxable,
            "deductions": p.deductions, "employer": p.employer, "net": p.net, "left_out": p.left_out,
            "payout": p.payout, "payout_reference": p.payout_reference}


def pay_to(x: e.PayTo) -> dict[str, Any]:
    return {"person": str(x.person_id), "method": x.method, "account": x.account, "network": x.network,
            "name": x.name, "updated_at": x.updated_at}
