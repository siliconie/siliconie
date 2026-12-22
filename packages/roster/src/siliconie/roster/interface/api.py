"""What other packages may use of roster.

    from siliconie.roster.interface import api as roster

    rider = roster.add(place, person, {"phone": "0712 000 000", "skills": ["driver", "motorcycle"]})
    roster.change(rider["id"], {"active": False})
    roster.of_place(place, "driver", inactive=False)
    roster.on_shift(rider["id"], now)        # the shift they are working, or None
    roster.shifts_of(place, person, start, end)   # a person's shifts there between two moments
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from ..application import crew
from . import shapes


def member(crew_id: Any) -> dict[str, Any] | None:
    """A crew member, or None."""
    try:
        return shapes.crew(crew.get(crew_id))
    except Exception:
        return None


def add(place: UUID, person: Any, given: dict[str, Any], *, crew_id: UUID | None = None) -> dict[str, Any]:
    """Put a member of the place on its crew (``name``, ``phone``, ``skills``). Conflict when they are not a member
    of the place, or are on its crew already."""
    return shapes.crew(crew.add(place, person, given, crew_id=crew_id))


def change(crew_id: Any, given: dict[str, Any], place: UUID | None = None) -> dict[str, Any]:
    return shapes.crew(crew.change(crew_id, given, place))


def of_place(place: UUID, skill: str = "", *, inactive: bool = True) -> list[dict[str, Any]]:
    return [shapes.crew(c) for c in crew.of_place(place, skill, inactive=inactive)]


def of_person(person: UUID) -> list[dict[str, Any]]:
    """Everywhere the person is on a crew."""
    return [shapes.crew(c) for c in crew.of_person(person)]


def on_shift(crew_id: UUID, at: datetime) -> dict[str, Any] | None:
    found = crew.on_shift(crew_id, at)
    return shapes.shift(found) if found else None


def shifts_of(place: UUID, person: UUID, start: datetime, end: datetime) -> list[dict[str, Any]]:
    return [shapes.shift(x) for x in crew.shifts_of(place, person, start, end)]
