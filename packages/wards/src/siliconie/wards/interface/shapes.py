"""How wards, beds, admissions and rounds are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def ward(w: e.Ward, beds: list[e.Bed] | None = None) -> dict[str, Any]:
    out = {"id": w.id, "name": w.name, "kind": w.kind, "sex": w.sex, "nightly": w.nightly, "currency": w.currency,
           "active": w.active}
    if beds is not None:
        out["beds"] = [bed(b) for b in beds]
    return out


def bed(b: e.Bed) -> dict[str, Any]:
    return {"id": b.id, "ward": b.ward_id, "label": b.label, "status": b.status, "admission": b.admission_id}


def _place(a: e.Admission) -> dict[str, Any]:
    last = a.moves[-1] if a.moves else {}
    return {"ward_name": last.get("ward_name", ""), "bed_label": last.get("bed_label", "")}


def board(a: e.Admission, name: str = "") -> dict[str, Any]:
    """What the ward board shows: who is in which bed, without the clinical record."""
    return {"id": a.id, "number": a.number, "patient": a.patient_id, "patient_name": name, "ward": a.ward_id,
            "bed": a.bed_id, **_place(a), "status": a.status, "admitted_at": a.admitted_at}


def admission(a: e.Admission) -> dict[str, Any]:
    return {"id": a.id, "number": a.number, "visit": a.visit_id, "patient": a.patient_id, "ward": a.ward_id,
            "bed": a.bed_id, **_place(a), "reason": a.reason, "consultant": a.consultant_id, "status": a.status,
            "moves": a.moves, "admitted_by": a.admitted_by, "admitted_at": a.admitted_at,
            "discharged_by": a.discharged_by, "discharged_at": a.discharged_at, "outcome": a.outcome,
            "summary": a.summary, "cancel_reason": a.cancel_reason}


def round_(r: e.Round) -> dict[str, Any]:
    return {"id": r.id, "note": r.note, "plan": r.plan, "by": r.by, "at": r.at}


def own(a: e.Admission) -> dict[str, Any]:
    """What a patient sees of their own stay: where, when, and the discharge summary, not the ward rounds."""
    return {"id": a.id, "number": a.number, **_place(a), "status": a.status, "admitted_at": a.admitted_at,
            "discharged_at": a.discharged_at, "outcome": a.outcome,
            "summary": a.summary if a.status == e.DISCHARGED else ""}
