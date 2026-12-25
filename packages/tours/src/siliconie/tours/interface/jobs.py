"""Work the platform does on its own, as jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command

from ..application import booking
from ..application.booking import EXPIRE
from ..application.events import DepartureSoon
from ..application.ports import store
from ..application.touring import REMIND
from ..domain import entities as e

INTERNAL = [EXPIRE, REMIND]


@dataclass
class One:
    id: UUID


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: One) -> dict[str, Any]:
    """When a held booking's time is up: given up if its deposit wasn't paid."""
    return {"outcome": booking.expire(ctx, data.id)}


@dataclass
class Soon:
    id: UUID
    starts_on: str


@command(REMIND, permission=REMIND, internal=True)
def remind(ctx: Context, data: Soon) -> dict[str, Any]:
    """A few days before a departure: its travellers are reminded, if it still goes that day."""
    d = store().departures.get(data.id)
    if d is None or d.status != e.SCHEDULED or str(d.starts_on) != data.starts_on:
        return {"outcome": "skipped"}
    people = sorted({x.person_id for x in booking.travelling(d)}, key=str)
    t = store().tours.get(d.tour_id)
    ctx.emit(DepartureSoon(departure=d.id, container=d.container_id, tour_title=t.title if t else "",
                           starts_on=str(d.starts_on), people=people))
    return {"outcome": "reminded", "people": len(people)}


OPERATIONS = [expire, remind]
