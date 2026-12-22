"""Where employment is installed, a person's manager decides their overtime and timesheets, and its staff are who
is expected at work."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.employment.interface import api as employment
from siliconie.kernel import plugin

from ..application.ports import People


@plugin("attendance_staff", default=True)
class Staff(People):
    def approver_of(self, place: UUID, person: UUID) -> UUID | None:
        return employment.manager_of(place, person)

    def team_of(self, place: UUID, manager: UUID) -> list[UUID]:
        return employment.team_of(place, manager)

    def everyone(self, place: UUID) -> list[UUID]:
        return employment.staff(place)


PLUGINS = [Staff]
LISTENERS: list[Any] = []
