"""What other packages may ask of tasks."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from ..application.work import today


def summary(place: UUID, scope_kind: str, scope_id: UUID) -> dict[str, Any]:
    """How the tasks in something stand: counts by status, how many are overdue, and the minutes logged on them."""
    s = store()
    counts = s.tasks.counts(place, scope_kind, scope_id)
    total = sum(n for k, n in counts.items() if k != "cancelled")
    done = counts.get("done", 0)
    return {"counts": counts, "total": total, "done": done, "progress": int(100 * done / total) if total else 0,
            "overdue": s.tasks.overdue(place, scope_kind, scope_id, today()),
            "minutes": s.entries.minutes(s.tasks.ids_in(place, scope_kind, scope_id))}
