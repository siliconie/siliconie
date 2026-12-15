"""How roster's records are shown."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def crew(c: e.Crew) -> dict[str, Any]:
    return {"id": c.id, "place": c.container_id, "person": c.person, "name": c.name, "phone": c.phone,
            "skills": c.skills, "active": c.active, "created_at": c.created_at}


def shift(x: e.Shift) -> dict[str, Any]:
    return {"id": x.id, "crew": x.crew_id, "starts_at": x.starts_at, "ends_at": x.ends_at, "asset": x.asset_id,
            "note": x.note, "cancelled": x.cancelled_at is not None}
