"""How lab tests and orders are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def test(t: e.Test) -> dict[str, Any]:
    return {"id": t.id, "code": t.code, "name": t.name, "sample": t.sample, "kind": t.kind, "unit": t.unit,
            "low": t.low, "high": t.high, "critical_low": t.critical_low, "critical_high": t.critical_high,
            "answers": t.answers, "abnormal": t.abnormal, "active": t.active}


def order(o: e.Order) -> dict[str, Any]:
    return {"id": o.id, "number": o.number, "visit": o.visit_id, "patient": o.patient_id, "ordered_by": o.ordered_by,
            "status": o.status, "urgent": o.urgent, "note": o.note, "created_at": o.created_at,
            "sample_number": o.sample_number, "collected_at": o.collected_at, "resulted_by": o.resulted_by,
            "resulted_at": o.resulted_at, "released_by": o.released_by, "released_at": o.released_at,
            "reason": o.reason, "items": o.items}


def own(o: e.Order) -> dict[str, Any]:
    return {"id": o.id, "number": o.number, "released_at": o.released_at,
            "items": [{k: i[k] for k in ("code", "name", "unit", "low", "high", "value", "flag", "comment")}
                      for i in o.items]}
