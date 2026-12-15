"""What other packages may use of schedules.

    from siliconie.schedules.interface import api as schedules

    trip = schedules.departure(departure_id)                 # with "room": what it can still carry
    hold = schedules.hold(departure_id, {"kg": 1200, "m3": 4}, "freight.booking", booking.id)
    schedules.release(hold["id"])                            # the booking was called off
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from ..application import timetables
from ..domain.entities import CANCELLED, DEPARTED, SCHEDULED  # noqa: F401
from . import shapes


def departure(departure_id: Any) -> dict[str, Any] | None:
    try:
        return shapes.departure(timetables.departure(departure_id))
    except Exception:
        return None


def departures(start: date, end: date, *, place: UUID | None = None, service: str = "",
               public: bool = False) -> list[dict[str, Any]]:
    return [shapes.departure(d) for d in timetables.departures(start, end, place=place, service=service,
                                                                public=public)]


def add_timetable(place: UUID, given: dict[str, Any]) -> dict[str, Any]:
    return shapes.timetable(timetables.add(place, given))


def hold(departure_id: Any, amounts: dict[str, Any], holder_type: str, holder_id: Any) -> dict[str, Any]:
    """Hold capacity on a departure: ``{"id", "departure", "amounts"}``. Conflict when it is full
    (``departure_full``) or no longer taking bookings (``departure_closed``)."""
    h = timetables.hold(departure_id, amounts, holder_type, holder_id)
    return {"id": h.id, "departure": h.departure_id, "amounts": {k: str(v) for k, v in h.amounts.items()}}


def release(hold_id: Any) -> bool:
    return timetables.release(hold_id)
