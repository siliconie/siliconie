"""A project holds tasks: its team sees them, its leads and members change them, and they can be given to anyone
on the team."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import plugin
from siliconie.tasks.interface.scopes import Scope

from ..application.ports import store
from ..domain import entities as e


@plugin("projects", default=True)
class ProjectTasks(Scope):
    kinds = (e.KIND,)

    def place_of(self, kind: str, thing: UUID) -> UUID | None:
        p = store().projects.get(thing)
        return p.container_id if p else None

    def may(self, kind: str, thing: UUID, person: UUID, write: bool) -> bool:
        found = store().members.find(thing, person)
        if found is None:
            return False
        if not write:
            return True
        p = store().projects.get(thing)
        return found.role != e.VIEWER and p is not None and p.status not in e.CLOSED

    def title(self, kind: str, thing: UUID) -> str:
        p = store().projects.get(thing)
        return p.name if p else ""

    def people(self, kind: str, thing: UUID) -> list[UUID]:
        return [x.person_id for x in store().members.of(thing) if x.role != e.VIEWER]
