"""What other health packages may ask of visits: a visit at a place, for prescriptions, lab orders and claims."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store


def visit(place: UUID, key: UUID) -> dict[str, Any] | None:
    """The visit's patient, status, clinician and when they arrived, or None when it isn't this place's."""
    v = store().visits.get(key)
    if v is None or v.container_id != place:
        return None
    return {"id": v.id, "number": v.number, "patient": v.patient_id, "status": v.status, "clinician": v.clinician_id,
            "arrived_at": v.arrived_at, "closed_at": v.closed_at, "diagnoses": list(v.diagnoses)}
