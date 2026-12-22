"""Where leave is installed, days on approved leave and the place's holidays are not counted absent."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.leave.interface import api as leave

from ..application.ports import Away


@plugin("attendance_leave", default=True)
class Leave(Away):
    def days_off(self, place: UUID, person: UUID, start: date, end: date) -> set[date]:
        return set(leave.days_off(place, person, start, end))

    def holidays(self, place: UUID, start: date, end: date) -> set[date]:
        return set(leave.holidays(place, start, end))


PLUGINS = [Leave]
LISTENERS: list[Any] = []
