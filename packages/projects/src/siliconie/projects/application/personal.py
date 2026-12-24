"""A person's data in projects: the teams they are on and the risks they own or raised. Erasing them takes them
off risks they own; their team places go, and the project records stay with the place."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    out = []
    for project_id in s.members.projects_of(person):
        p = s.projects.get(project_id)
        if p is not None:
            out.append({"place": str(p.container_id), "project": p.name,
                        "role": s.members.find(p.id, person).role})
    return {"projects": out}


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    n = s.risks.clear_person(person)
    for project_id in s.members.projects_of(person):
        found = s.members.find(project_id, person)
        if found is not None:
            s.members.remove(found.id)
            n += 1
    return n
