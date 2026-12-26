"""How defects and liability periods are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def defect(d: e.Defect, overdue: bool | None = None) -> dict[str, Any]:
    out = {"id": d.id, "number": d.number, "title": d.title, "location": d.location, "about": d.about,
           "trade": d.trade, "priority": d.priority, "description": d.description, "photos": d.photos,
           "raised_by": d.raised_by, "raised_at": d.raised_at, "assignee": d.assignee_id, "due_on": d.due_on,
           "status": d.status, "in_liability": d.in_liability, "disputed": d.disputed, "fixed_by": d.fixed_by,
           "fixed_at": d.fixed_at, "fix_note": d.fix_note, "fix_photos": d.fix_photos, "closed_by": d.closed_by,
           "closed_at": d.closed_at, "history": d.history}
    if overdue is not None:
        out["overdue"] = overdue
    return out


def period(p: e.Period, today: Any = None) -> dict[str, Any]:
    out = {"id": p.id, "about": p.about, "name": p.name, "handed_over_on": p.handed_over_on, "months": p.months,
           "ends_on": p.ends_on, "notes": p.notes}
    if today is not None:
        out["days_left"] = max(0, (p.ends_on - today).days)
    return out
