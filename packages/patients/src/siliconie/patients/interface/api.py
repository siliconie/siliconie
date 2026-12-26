"""What other health packages may ask of patients: a patient at a place, for visits, prescriptions and labs."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import records
from . import shapes


def patient(place: UUID, key: UUID) -> dict[str, Any] | None:
    """The patient's details (no clinical record), or None when they aren't this place's."""
    p = records.patient_for(place, key)
    return shapes.patient(p) if p is not None else None


def allergies(place: UUID, key: UUID) -> list[dict]:
    """What the patient reacts to, for checking a prescription against."""
    p = records.patient_for(place, key)
    return list(p.allergies) if p is not None else []


def person_of(place: UUID, key: UUID) -> UUID | None:
    """The patient's own account, when linked."""
    p = records.patient_for(place, key)
    return p.person_id if p is not None else None


def of_person(place: UUID, person: UUID) -> list[UUID]:
    """The patient records at this place linked to a person's account."""
    return [p.id for p in records.of_person(place, person)]


def looked(ctx: Context, key: UUID, what: str = "viewed", note: str = "") -> None:
    """Log that another package showed part of this patient's record (such as a visit)."""
    p = records.patient_for(ctx.container.id, key)
    if p is not None:
        records.log(ctx, p, what, note)


def register(ctx: Context, given: dict[str, Any]) -> dict[str, Any]:
    """Register a patient at ``ctx``'s place from another package, such as a newborn from maternity: ``name``,
    ``sex``, ``date_of_birth`` and the other details. Answers the patient's details."""
    return shapes.patient(records.register(ctx, given))
