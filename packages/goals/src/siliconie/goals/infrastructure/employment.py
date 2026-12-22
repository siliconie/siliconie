"""Where employment is installed, a person's manager sets and agrees their goals."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.employment.interface import api as employment
from siliconie.kernel import plugin

from ..application.ports import People


@plugin("goals_managers", default=True)
class Managers(People):
    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return employment.manager_of(place, person)

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return employment.team_of(place, manager)


PLUGINS = [Managers]
LISTENERS: list[Any] = []
