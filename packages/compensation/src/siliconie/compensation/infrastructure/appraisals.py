"""Where appraisals is installed, a person's pay shows how they were last rated."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.appraisals.interface import api as appraisals
from siliconie.kernel import plugin

from ..application.ports import Ratings


@plugin("compensation_ratings", default=True)
class Last(Ratings):
    def last(self, place: UUID, person: UUID) -> dict[str, Any] | None:
        found = appraisals.ratings(place, person)
        return found[0] if found else None


PLUGINS = [Last]
LISTENERS: list[Any] = []
