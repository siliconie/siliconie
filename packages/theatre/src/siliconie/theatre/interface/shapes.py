"""How theatres and operations are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def room(r: e.Room) -> dict[str, Any]:
    return {"id": r.id, "name": r.name, "active": r.active}


def listed(o: e.Operation, name: str = "") -> dict[str, Any]:
    """What a theatre list shows: who, what, when and where it stands, without the record."""
    return {"id": o.id, "number": o.number, "patient": o.patient_id, "patient_name": name, "theatre": o.room_id,
            "procedure": o.procedure, "urgency": o.urgency, "scheduled_at": o.scheduled_at, "minutes": o.minutes,
            "surgeon": o.surgeon_id, "status": o.status, "checks_done": sorted(o.checks)}


def operation(o: e.Operation) -> dict[str, Any]:
    return {**listed(o), "visit": o.visit_id, "code": o.code, "anaesthetist": o.anaesthetist_id,
            "checks": o.checks, "booked_by": o.booked_by, "booked_at": o.booked_at, "started_at": o.started_at,
            "finished_at": o.finished_at, "record": o.record, "addenda": o.addenda,
            "cancel_reason": o.cancel_reason}


def own(o: e.Operation) -> dict[str, Any]:
    """What a patient sees of their own operation: what, when and whether it's done, not the record."""
    return {"id": o.id, "number": o.number, "procedure": o.procedure, "scheduled_at": o.scheduled_at,
            "status": o.status, "finished_at": o.finished_at}


def checklist() -> dict[str, Any]:
    return {phase: [{"item": k, "na_allowed": v} for k, v in items.items()] for phase, items in e.CHECKLIST.items()}
