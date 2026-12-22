"""Where positions is installed, an opening may be for one of the place's positions."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.positions.interface import api as positions

from ..application.ports import Positions


@plugin("hiring_positions", default=True)
class Seats(Positions):
    def title_of(self, place: UUID, position: UUID) -> str | None:
        found = positions.position(position)
        return found["title"] if found is not None and found["container"] == place else None


PLUGINS = [Seats]
LISTENERS: list[Any] = []
