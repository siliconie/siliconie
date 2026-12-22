"""A position as a skills target, where skills is installed: what its holders need to know."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.skills.interface.targets import Target

from ..application.ports import store
from ..domain import entities as e


def _position(target_id: Any) -> e.Position | None:
    try:
        return store().positions.get(UUID(str(target_id)))
    except ValueError:
        return None


@plugin("position_skills", default=True)
class Positions(Target):
    type = e.POSITION

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        found = _position(target_id)
        return found.container_id if found else None

    def title(self, ctx: Any, target_id: str) -> str:
        found = _position(target_id)
        if found is None:
            return ""
        if found.title:
            return found.title
        job = store().jobs.get(found.job_id)
        return job.title if job else ""

    def link(self, ctx: Any, target_id: str) -> str:
        return f"/positions/{target_id}"


PLUGINS = [Positions]
LISTENERS: list[Any] = []
