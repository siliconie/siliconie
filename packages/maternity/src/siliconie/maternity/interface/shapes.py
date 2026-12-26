"""How pregnancies and antenatal contacts are shown in answers."""
from __future__ import annotations

from datetime import date
from typing import Any

from ..domain import entities as e


def pregnancy(x: e.Pregnancy, name: str = "") -> dict[str, Any]:
    return {"id": x.id, "number": x.number, "patient": x.patient_id, "patient_name": name, "lmp": x.lmp,
            "edd": x.edd, "gravida": x.gravida, "para": x.para, "risks": x.risks, "status": x.status,
            "opened_at": x.opened_at, "delivery": x.delivery, "ending": x.ending, "ended_on": x.ended_on,
            "ending_note": x.ending_note}


def contact(c: e.Contact) -> dict[str, Any]:
    return {"id": c.id, "on": c.on, "weeks": c.weeks, "weight_kg": c.weight_kg, "systolic": c.systolic,
            "diastolic": c.diastolic, "fundal_height_cm": c.fundal_height_cm,
            "fetal_heart_rate": c.fetal_heart_rate, "presentation": c.presentation, "flags": c.flags,
            "notes": c.notes, "next_due": c.next_due, "by": c.by}


def due(x: e.Pregnancy, when: date | None, flags: list[str], name: str) -> dict[str, Any]:
    return {"id": x.id, "number": x.number, "patient": x.patient_id, "patient_name": name, "edd": x.edd,
            "next_due": when, "flags": flags, "risks": bool(x.risks)}


def own(x: e.Pregnancy, contacts: list[e.Contact]) -> dict[str, Any]:
    """What a mother sees: her due date, her contacts' dates and the next one; not the clinical notes."""
    return {"id": x.id, "number": x.number, "edd": x.edd, "status": x.status,
            "contacts": [c.on for c in contacts], "next_due": contacts[-1].next_due if contacts else None,
            "delivered_at": x.delivery.get("at")}
