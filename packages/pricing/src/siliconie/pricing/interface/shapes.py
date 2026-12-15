"""How rates are shown. Money is decimal strings."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def rate(r: e.Rate) -> dict[str, Any]:
    return {"id": r.id, "place": r.container_id, "service": r.service, "name": r.name, "area": r.area, "currency": r.currency,
            "base": str(r.base), "per_kg": str(r.per_kg), "per_km": str(r.per_km), "minimum": str(r.minimum),
            "free_over": None if r.free_over is None else str(r.free_over), "surcharges": r.surcharges,
            "eta_days": r.eta_days, "active": r.active}


def quote(q: dict[str, Any]) -> dict[str, Any]:
    return {**q, "fee": str(q["fee"])}
