"""How tariff rates and declarations are shown."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def rate(r: e.Rate) -> dict[str, Any]:
    return {"hs_prefix": r.hs_prefix, "duty": str(r.duty), "excise": str(r.excise), "vat": str(r.vat),
            "label": r.label}


def declaration(d: e.Declaration) -> dict[str, Any]:
    return {"id": d.id, "agent": d.container_id, "client": d.client_id, "direction": d.direction,
            "reference": d.reference, "currency": d.currency, "lines": d.lines, "freight": str(d.freight),
            "insurance": str(d.insurance), "fee": str(d.fee), "duties": d.duties,
            "subject_type": d.subject_type or None, "subject_id": d.subject_id or None, "status": d.status,
            "entry_number": d.entry_number or None, "steps": d.steps, "note": d.note, "created_at": d.created_at}
