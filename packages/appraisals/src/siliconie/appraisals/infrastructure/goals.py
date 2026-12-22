"""Where goals is installed, a review shows the person's goals due in the period, as they stood when it opened."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.goals.interface import api as goals
from siliconie.kernel import plugin

from ..application.ports import Goals


@plugin("appraisals_goals", default=True)
class PeopleGoals(Goals):
    def goals_of(self, place: UUID, person: UUID, start: date, end: date) -> list[dict[str, Any]]:
        return goals.of_person(place, person, start, end)


PLUGINS = [PeopleGoals]
LISTENERS: list[Any] = []
