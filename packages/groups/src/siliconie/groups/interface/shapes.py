"""How groups are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import working
from ..application.ports import store
from ..domain import entities as e


def group(g: e.Group, *, figures: bool = False) -> dict[str, Any]:
    out = {"id": g.id, "name": g.name, "kind": g.kind, "parent": g.parent_id, "description": g.description,
           "meets": g.meets, "location": g.location, "joining": g.joining, "capacity": g.capacity,
           "status": g.status, "members": len(working.active_members(g))}
    if figures:
        out["summary"] = working.summary(g)
    return out


def member(m: e.Member) -> dict[str, Any]:
    return {"person": m.person_id, "role": m.role, "status": m.status, "joined_on": m.joined_on,
            "left_on": m.left_on}


def meeting(x: e.Meeting) -> dict[str, Any]:
    marks = store().attendances.of(x.id)
    return {"id": x.id, "group": x.group_id, "held_on": x.held_on, "title": x.title, "location": x.location,
            "adults": x.adults, "children": x.children, "visitors": x.visitors, "notes": x.notes,
            "present": sum(1 for a in marks if a.status == e.PRESENT),
            "attendance": {str(a.person_id): a.status for a in marks}}
