"""How tracking's records are shown."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def milestone(x: e.Milestone, *, full: bool = True) -> dict[str, Any]:
    """``full`` adds the note, who recorded it and where; without it, only the step and when."""
    out: dict[str, Any] = {"code": x.code, "at": x.at}
    if full:
        out.update({"note": x.note, "by": x.by, "lat": x.lat, "lng": x.lng})
    return out


def position(x: e.Position | None) -> dict[str, Any] | None:
    if x is None:
        return None
    return {"lat": x.lat, "lng": x.lng, "accuracy_m": x.accuracy_m, "at": x.at}
