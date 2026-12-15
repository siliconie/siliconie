"""How assets are shown. Capacities are decimal strings."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def asset(a: e.Asset) -> dict[str, Any]:
    return {"id": a.id, "place": a.container_id, "kind": a.kind, "name": a.name, "identifier": a.identifier,
            "mode": a.mode, "capacity_kg": None if a.capacity_kg is None else str(a.capacity_kg),
            "capacity_m3": None if a.capacity_m3 is None else str(a.capacity_m3), "seats": a.seats,
            "status": a.status, "active": a.active, "notes": a.notes, "updated_at": a.updated_at}
