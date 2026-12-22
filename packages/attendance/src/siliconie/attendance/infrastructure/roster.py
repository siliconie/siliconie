"""Where roster is installed, a person's shift says when their day starts, for counting them late."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.roster.interface import api as roster

from ..application.ports import Schedule


@plugin("attendance_shifts", default=True)
class Shifts(Schedule):
    def start_of(self, place: UUID, person: UUID, start: datetime, end: datetime) -> datetime | None:
        found = [x["starts_at"] for x in roster.shifts_of(place, person, start, end) if x["starts_at"] >= start]
        return min(found) if found else None


PLUGINS = [Shifts]
LISTENERS: list[Any] = []
