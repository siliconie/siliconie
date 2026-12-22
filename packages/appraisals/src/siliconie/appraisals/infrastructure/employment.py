"""Where employment is installed, its staff are reviewed and a person's manager writes their manager review."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.employment.interface import api as employment
from siliconie.kernel import plugin

from ..application.ports import People


@plugin("appraisals_staff", default=True)
class Staff(People):
    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return employment.manager_of(place, person)

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return employment.team_of(place, manager)

    def everyone(self, place: UUID) -> list[UUID]:
        return employment.staff(place)


PLUGINS = [Staff]
LISTENERS: list[Any] = []
