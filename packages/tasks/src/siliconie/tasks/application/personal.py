"""A person's data in tasks: tasks given to them and time they logged. Erasing them clears the notes on their time;
tasks and hours stay with the place, as its record of work done."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"tasks": [{"place": str(t.container_id), "title": t.title, "status": t.status,
                       "due_on": str(t.due_on or "")} for t in s.tasks.everywhere(person)],
            "time": [{"task": str(x.task_id), "on": str(x.on), "minutes": x.minutes, "note": x.note}
                     for x in s.entries.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    return store().entries.clear_notes(person)
