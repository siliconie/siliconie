"""How vaccines, doses and cards are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def vaccine(v: e.Vaccine) -> dict[str, Any]:
    return {"id": v.id, "code": v.code, "name": v.name, "weeks": v.weeks, "active": v.active}


def dose(d: e.Dose) -> dict[str, Any]:
    return {"id": d.id, "patient": d.patient_id, "vaccine": d.vaccine_id, "code": d.code, "dose": d.dose,
            "given_on": d.given_on, "batch": d.batch, "site": d.site, "notes": d.notes, "status": d.status,
            "void_reason": d.void_reason, "by": d.by}


def card(patient: Any, rows: list[dict[str, Any]], doses: list[e.Dose]) -> dict[str, Any]:
    return {"patient": patient, "schedule": rows,
            "doses": [dose(d) for d in doses],
            "overdue": sum(1 for r in rows if r["status"] == "overdue"),
            "next": min((r["due_on"] for r in rows if r["status"] != "given"), default=None)}


def own(p: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What a patient or parent sees: each dose's day and whether it was given; no batch or notes."""
    return {"patient": p["id"], "name": p.get("name", ""),
            "schedule": [{"code": r["code"], "name": r["name"], "dose": r["dose"], "due_on": r["due_on"],
                          "status": r["status"], "given_on": r["given_on"]} for r in rows]}
