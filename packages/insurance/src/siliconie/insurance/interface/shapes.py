"""How schemes, cover and claims are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def scheme(s: e.Scheme) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "kind": s.kind, "code": s.code, "contact": s.contact,
            "currency": s.currency, "active": s.active}


def cover(c: e.Cover) -> dict[str, Any]:
    return {"id": c.id, "patient": c.patient_id, "scheme": c.scheme_id, "member_number": c.member_number,
            "holder": c.holder, "valid_from": c.valid_from, "valid_to": c.valid_to, "active": c.active}


def claim(c: e.Claim) -> dict[str, Any]:
    return {"id": c.id, "number": c.number, "visit": c.visit_id, "patient": c.patient_id, "cover": c.cover_id,
            "scheme": c.scheme_id, "currency": c.currency, "items": c.items, "total": c.total, "status": c.status,
            "approved": c.approved, "decision_note": c.decision_note, "reference": c.reference,
            "created_at": c.created_at, "submitted_at": c.submitted_at, "decided_at": c.decided_at,
            "paid_at": c.paid_at, "paid_reference": c.paid_reference}
