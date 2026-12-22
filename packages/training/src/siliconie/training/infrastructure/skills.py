"""Where skills is installed, a course names skills, held at their level once it is passed."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.skills.interface import api as skills

from ..application.ports import Skills


@plugin("training_skills", default=True)
class Held(Skills):
    def hold(self, ctx: Any, person: UUID, skill: Any, level: int, evidence: str) -> None:
        skills.hold(ctx, person, skill, level, evidence)

    def check(self, ctx: Any, skill: Any) -> bool:
        return skills.known(ctx, skill)


PLUGINS = [Held]
LISTENERS: list[Any] = []
