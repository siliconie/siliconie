"""Skills' rules, apart from any storage."""
from __future__ import annotations

from datetime import date
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def day(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(field, "invalid_date") from None


def level(value: Any) -> int:
    if isinstance(value, str) and value in e.LEVELS.values():
        return next(k for k, v in e.LEVELS.items() if v == value)
    if isinstance(value, bool) or not isinstance(value, int) or value not in e.LEVELS:
        raise Rejected("level", "invalid_level")
    return value


def fit(needs: list[e.Need], held: dict[Any, int]) -> dict[str, Any]:
    """How a person's skills meet a target's needs: each need met, short (held lower) or missing, and a score
    from 0 to 100 that counts required needs twice."""
    rows, got, out_of = [], 0.0, 0.0
    for n in needs:
        have = held.get(n.skill_id, 0)
        state = "met" if have >= n.level else "short" if have else "missing"
        weight = 2 if n.required else 1
        out_of += weight
        got += weight * min(have, n.level) / n.level
        rows.append({"need": n, "have": have, "state": state})
    missing_required = sum(1 for r in rows if r["state"] != "met" and r["need"].required)
    return {"rows": rows, "score": round(100 * got / out_of) if out_of else 100,
            "ready": missing_required == 0}
