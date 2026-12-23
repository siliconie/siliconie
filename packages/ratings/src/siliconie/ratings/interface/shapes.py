"""How ratings look to callers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def rating(r: e.Rating, staff: bool = False) -> dict[str, Any]:
    out = {"id": str(r.id), "type": r.type, "subject": r.subject_id, "person": str(r.person_id), "score": r.score,
           "criteria": r.criteria, "text": r.text, "reply": r.reply, "replied_at": r.replied_at,
           "created_at": r.created_at, "updated_at": r.updated_at}
    if staff:
        out.update(hidden=r.hidden, hidden_reason=r.hidden_reason)
    return out
