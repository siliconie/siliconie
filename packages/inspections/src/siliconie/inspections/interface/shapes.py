"""How checklists, inspections and actions are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def checklist(c: e.Checklist) -> dict[str, Any]:
    return {"id": c.id, "name": c.name, "kind": c.kind, "items": c.items, "pass_mark": c.pass_mark,
            "version": c.version, "active": c.active}


def inspection(x: e.Inspection, actions: list[e.Action] | None = None) -> dict[str, Any]:
    out = {"id": x.id, "number": x.number, "checklist": x.checklist_id, "checklist_name": x.checklist_name,
           "version": x.version, "kind": x.kind, "subject": x.subject, "about": x.about, "inspector": x.inspector_id,
           "status": x.status, "items": x.items, "pass_mark": x.pass_mark, "score": x.score, "passed": x.passed,
           "critical_failed": x.critical_failed, "answered": sum(1 for i in x.items if i.get("answer")),
           "started_at": x.started_at, "submitted_at": x.submitted_at, "notes": x.notes}
    if actions is not None:
        out["actions"] = [action(a) for a in actions]
    return out


def action(a: e.Action, overdue: bool | None = None) -> dict[str, Any]:
    out = {"id": a.id, "inspection": a.inspection_id, "item": a.item_key, "title": a.title, "critical": a.critical,
           "owner": a.owner_id, "due_on": a.due_on, "status": a.status, "done_by": a.done_by, "done_at": a.done_at,
           "note": a.done_note, "verified_by": a.verified_by, "verified_at": a.verified_at}
    if overdue is not None:
        out["overdue"] = overdue
    return out
