"""A person's data in employment: their staff records, employments, contracts and warnings.

Erasing them clears their private details (birth day, national id, emergency contact, work email and phone, notes);
the employer keeps that they were employed, when and in which position, as the law usually asks."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import now, store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    out = []
    s = store()
    for x in s.employees.everywhere(person):
        ms = s.employments.of(x.id)
        out.append({"place": str(x.container_id), "number": x.number, "status": x.status,
                    "work_email": x.work_email, "work_phone": x.work_phone,
                    "birth_day": x.birth_day.isoformat() if x.birth_day else None, "national_id": x.national_id,
                    "emergency_name": x.emergency_name, "emergency_phone": x.emergency_phone,
                    "employments": [{"position": str(m.position_id), "type": m.type, "status": m.status,
                                     "start_on": str(m.start_on or ""), "end_on": str(m.end_on or ""),
                                     "end_reason": m.end_reason} for m in ms],
                    "contracts": [{"kind": c.kind, "title": c.title, "terms": c.terms, "status": c.status,
                                   "start_on": str(c.start_on or ""), "end_on": str(c.end_on or "")}
                                  for c in s.contracts.of([m.id for m in ms])],
                    "warnings": [{"level": w.level, "reason": w.reason, "issued_on": str(w.issued_on),
                                  "withdrawn": w.withdrawn} for w in s.warnings.of(x.id)]})
    return {"staff_records": out}


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    found = s.employees.everywhere(person)
    for x in found:
        x.birth_day, x.national_id, x.emergency_name, x.emergency_phone = None, "", "", ""
        x.work_email, x.work_phone, x.note, x.updated_at = "", "", "", now()
        s.employees.save(x)
    for ev in s.events.by_person(person):
        ev.by = None
        s.events.save(ev)
    return len(found)
