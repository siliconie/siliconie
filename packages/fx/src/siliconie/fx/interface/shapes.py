"""How fx's records look to callers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def rate(r: e.Rate) -> dict[str, Any]:
    return {"id": str(r.id), "scope": e.PLACE if r.container_id else e.PLATFORM, "base": r.base, "quote": r.quote,
            "rate": r.rate, "effective_at": r.effective_at, "source": r.source, "note": r.note,
            "recorded_by": str(r.recorded_by) if r.recorded_by else None}


def conversion(c: dict[str, Any]) -> dict[str, Any]:
    return {**c, "rate_id": str(c["rate_id"]) if c.get("rate_id") else None}
