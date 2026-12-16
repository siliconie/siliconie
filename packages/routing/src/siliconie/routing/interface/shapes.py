"""How trips are shown."""
from __future__ import annotations

from typing import Any

from siliconie.geo.interface import api as geo

from ..domain import entities as e


def point(address: dict[str, Any]) -> dict[str, Any] | None:
    """Where the stop is on the map; ``exact`` is False when only its district or region is known."""
    found, exact = geo.where(address)
    return None if found is None else {"lat": found[0], "lng": found[1], "exact": exact}


def stop(s: e.Stop) -> dict[str, Any]:
    return {"id": s.id, "position": s.position, "kind": s.kind, "address": s.address, "point": point(s.address),
            "subject_type": s.subject_type,
            "subject_ids": s.subject_ids, "note": s.note, "status": s.status, "reason": s.reason,
            "arrived_at": s.arrived_at, "done_at": s.done_at}


def trip(t: e.Trip) -> dict[str, Any]:
    return {"id": t.id, "place": t.container_id, "name": t.name, "crew": t.crew_id, "asset": t.asset_id,
            "status": t.status, "planned_for": t.planned_for, "distance_km": t.distance_km,
            "started_at": t.started_at, "finished_at": t.finished_at,
            "done": sum(1 for s in t.stops if s.status in e.SETTLED), "stops": [stop(s) for s in t.stops]}
