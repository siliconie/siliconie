"""How prescriptions are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def prescription(p: e.Prescription) -> dict[str, Any]:
    return {"id": p.id, "number": p.number, "visit": p.visit_id, "patient": p.patient_id,
            "prescriber": p.prescriber_id, "status": p.status, "items": p.items,
            "allergy_override": p.allergy_override, "note": p.note, "created_at": p.created_at,
            "dispensings": p.dispensings, "reason": p.reason}


def own(p: e.Prescription) -> dict[str, Any]:
    return {"id": p.id, "number": p.number, "status": p.status, "created_at": p.created_at,
            "items": [{k: i[k] for k in ("medicine", "strength", "form", "per_dose", "times_a_day", "days",
                                         "instructions", "quantity", "dispensed")} for i in p.items]}
