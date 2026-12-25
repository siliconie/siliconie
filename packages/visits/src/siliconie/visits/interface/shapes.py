"""How visits are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e
from ..domain import rules


def visit(v: e.Visit, *, notes: bool = True) -> dict[str, Any]:
    out = {"id": v.id, "number": v.number, "patient": v.patient_id, "kind": v.kind, "status": v.status,
           "priority": v.priority, "complaint": v.complaint, "booking": v.booking_id, "arrived_at": v.arrived_at,
           "flags": v.flags, "clinician": v.clinician_id, "outcome": v.outcome, "closed_at": v.closed_at}
    if notes:
        out.update({"vitals": v.vitals, "bmi": rules.bmi(v.vitals), "triaged_at": v.triaged_at,
                    "seen_at": v.seen_at, "history": v.history, "examination": v.examination, "plan": v.plan,
                    "diagnoses": v.diagnoses, "addenda": v.addenda, "outcome_note": v.outcome_note,
                    "reason": v.reason})
    return out


def own(v: e.Visit) -> dict[str, Any]:
    """What a patient sees of their own visit."""
    return {"id": v.id, "number": v.number, "kind": v.kind, "arrived_at": v.arrived_at, "closed_at": v.closed_at,
            "diagnoses": v.diagnoses, "plan": v.plan, "outcome": v.outcome, "vitals": v.vitals,
            "bmi": rules.bmi(v.vitals)}
