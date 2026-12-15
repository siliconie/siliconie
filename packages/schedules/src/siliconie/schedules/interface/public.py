"""What anyone may see: public departures between two places, with what they can still carry."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from siliconie.kernel import Context, Limit, query

from ..application import timetables
from ..application.ports import refusals
from ..domain import rules
from . import shapes

LOOK = "schedules.public"
LOOK_LIMIT = (Limit(60, 60, per="address"),)


@dataclass
class Search:
    service: str
    start: date
    end: date
    origin: dict[str, Any] = field(default_factory=dict)  # region, maybe district
    destination: dict[str, Any] = field(default_factory=dict)
    room: dict[str, Any] = field(default_factory=dict)  # only departures that can still carry this much


@query("schedules.departure.search", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def departure_search(ctx: Context, data: Search) -> list[dict[str, Any]]:
    """Public departures of a service on these days (at most 62), from and to a region (and district)."""
    with refusals():
        room = rules.amounts(data.room, "room")
    found = timetables.departures(data.start, data.end, service=data.service, public=True,
                                  origin=data.origin or None, destination=data.destination or None, room=room)
    return [shapes.departure(d, public=True) for d in found]


OPERATIONS = [departure_search]
