"""How tasks are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def brief(t: e.Task, who: dict[UUID, str] | None = None) -> dict[str, Any]:
    who = who if who is not None else names(t.assignees)
    done = sum(1 for i in t.checklist if i.get("done"))
    return {"id": t.id, "title": t.title, "status": t.status, "priority": t.priority,
            "assignees": [{"id": p, "name": who.get(p, "")} for p in t.assignees], "due_on": t.due_on,
            "scope_kind": t.scope_kind, "scope_id": t.scope_id, "group_id": t.group_id, "parent": t.parent_id,
            "tags": t.tags, "checklist_done": done, "checklist_total": len(t.checklist), "position": t.position}


def many(found: list[e.Task]) -> list[dict[str, Any]]:
    who = names(p for t in found for p in t.assignees)
    return [brief(t, who) for t in found]


def task(t: e.Task) -> dict[str, Any]:
    s = store()
    under = s.tasks.children(t.id)
    needs = s.tasks.many(s.links.needs(t.id))
    entries = s.entries.page(t.container_id, None, 20, task=t.id)
    who = names([*t.assignees, *(x.person_id for x in entries), t.created_by])
    return {**brief(t, who), "description": t.description, "start_on": t.start_on, "checklist": t.checklist,
            "estimate_hours": t.estimate_hours, "created_by": {"id": t.created_by, "name": who.get(t.created_by, "")},
            "created_at": t.created_at, "updated_at": t.updated_at, "completed_at": t.completed_at,
            "subtasks": many(under),
            "needs": [{"id": n.id, "title": n.title, "status": n.status} for n in needs],
            "minutes": s.entries.minutes([t.id, *(c.id for c in under)]),
            "time": [entry(x, who) for x in entries]}


def entry(x: e.Entry, who: dict[UUID, str] | None = None) -> dict[str, Any]:
    who = who if who is not None else names([x.person_id])
    return {"id": x.id, "task": x.task_id, "person": {"id": x.person_id, "name": who.get(x.person_id, "")},
            "on": x.on, "minutes": x.minutes, "note": x.note, "billable": x.billable}
