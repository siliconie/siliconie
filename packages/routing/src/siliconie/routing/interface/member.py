"""Routing for the people who go (``member``): their trips, and moving their stops on."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import trips
from . import shapes

MEMBER = ["member"]
GO = "routing.go"
PERMISSIONS = [GO]


@query("routing.trip.mine", permission=GO, audiences=MEMBER)
def trip_mine(ctx: Context) -> list[dict[str, Any]]:
    """Your trips not over yet, soonest first, in every place you are on a crew."""
    return [shapes.trip(t) for t in trips.mine(ctx.actor.id)]


@dataclass
class Progress:
    trip: UUID
    stop: UUID
    status: str  # arrived, done or skipped
    reason: str = ""


@command("routing.stop.record", permission=GO, audiences=MEMBER)
def stop_record(ctx: Context, data: Progress) -> dict[str, Any]:
    """Move a stop of your trip on: arrived, done, or skipped (saying why)."""
    return shapes.trip(trips.record(ctx, data.trip, data.stop, data.status, data.reason, person=ctx.actor.id))


OPERATIONS = [trip_mine, stop_record]
