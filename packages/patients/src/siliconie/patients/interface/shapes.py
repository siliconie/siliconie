"""How patients are shown in answers. Clinical parts only for clinical staff and the patient."""
from __future__ import annotations

from typing import Any

from ..application.ports import today
from ..domain import entities as e
from ..domain import rules


def patient(p: e.Patient, *, clinical: bool = False) -> dict[str, Any]:
    out = {"id": p.id, "number": p.number, "name": p.name, "sex": p.sex, "date_of_birth": p.date_of_birth,
           "age": rules.age(p.date_of_birth, today()), "phone": p.phone, "active": p.active,
           "linked": p.person_id is not None}
    if clinical:
        out.update({"email": p.email, "address": p.address, "national_id": p.national_id,
                    "next_of_kin": p.next_of_kin, "blood_group": p.blood_group, "allergies": p.allergies,
                    "conditions": p.conditions, "notes": p.notes, "created_at": p.created_at,
                    "changed_at": p.changed_at})
    return out


def access(a: e.Access) -> dict[str, Any]:
    return {"by": a.by, "what": a.what, "at": a.at, "note": a.note}
