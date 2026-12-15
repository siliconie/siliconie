"""How claims are shown. Money is decimal strings."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def claim(c: e.Claim) -> dict[str, Any]:
    return {"id": c.id, "against": c.container_id, "subject_type": c.subject_type, "subject_id": c.subject_id,
            "kind": c.kind, "amount": str(c.amount), "currency": c.currency, "description": c.description,
            "files": c.files, "status": c.status, "for_place": c.claimant_place,
            "approved_amount": None if c.approved_amount is None else str(c.approved_amount),
            "decision": c.decision, "decided_at": c.decided_at, "created_at": c.created_at}
