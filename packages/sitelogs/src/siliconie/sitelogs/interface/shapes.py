"""How sites and logs are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def site(s: e.Site) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "code": s.code, "address": s.address, "project": s.project_id,
            "manager": s.manager_id, "active": s.active}


def log(x: e.Log) -> dict[str, Any]:
    return {"id": x.id, "site": x.site_id, "day": x.day, "status": x.status, "weather": x.weather,
            "workforce": x.workforce, "on_site": sum(w["count"] for w in x.workforce), "equipment": x.equipment,
            "work": x.work, "deliveries": x.deliveries, "visitors": x.visitors, "delays": x.delays,
            "notes": x.notes, "photos": x.photos, "written_by": x.written_by, "signed_by": x.signed_by,
            "signed_at": x.signed_at, "countersigned_by": x.countersigned_by,
            "countersigned_at": x.countersigned_at, "returned": x.returned, "remarks": x.remarks}
