"""Routing for a place's staff (``manage``): plan trips, change them while planned, and follow them."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import trips
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
PLAN = "routing.plan"
READ = "routing.read"
PERMISSIONS = [PLAN, READ]


@dataclass
class Plan:
    stops: list[dict[str, Any]]  # each: kind (pickup, dropoff, visit), address, subject_type, subject_ids, note
    name: str = ""
    crew: UUID | None = None
    asset: UUID | None = None
    planned_for: datetime | None = None
    optimise: bool = False


@command("routing.trip.plan", permission=PLAN, audiences=MANAGE)
def trip_plan(ctx: Context, data: Plan) -> dict[str, Any]:
    """Plan a trip: its stops, who goes and with what. ``optimise`` puts pick-ups first, then each stop nearest the
    one before."""
    return shapes.trip(trips.plan(ctx.container.id, vars(data), by=ctx.actor.id if ctx.actor else None))


@dataclass
class Change:
    id: UUID
    name: str | None = None
    crew: UUID | None = None
    asset: UUID | None = None
    planned_for: datetime | None = None
    stops: list[dict[str, Any]] | None = None
    optimise: bool = False


@command("routing.trip.update", permission=PLAN, audiences=MANAGE)
def trip_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a planned trip; ``stops`` replaces all of them."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    return shapes.trip(trips.change(data.id, given, ctx.container.id))


@dataclass
class Listing(Page):
    status: str = ""


@query("routing.trip.list", permission=READ, audiences=MANAGE)
def trip_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's trips, newest first, or those in one state (planned, started, finished, cancelled)."""
    return page_of(ctx, lambda after, limit: store().trips.page(ctx.container.id, data.status, after, limit), data,
                   shapes.trip)


@dataclass
class ById:
    id: UUID


@query("routing.trip.show", permission=READ, audiences=MANAGE)
def trip_show(ctx: Context, data: ById) -> dict[str, Any]:
    return shapes.trip(trips.get(data.id, ctx.container.id))


@command("routing.trip.start", permission=PLAN, audiences=MANAGE)
def trip_start(ctx: Context, data: ById) -> dict[str, Any]:
    return shapes.trip(trips.start(data.id, ctx.container.id))


@command("routing.trip.cancel", permission=PLAN, audiences=MANAGE)
def trip_cancel(ctx: Context, data: ById) -> dict[str, Any]:
    return shapes.trip(trips.cancel(data.id, ctx.container.id))


@dataclass
class Progress:
    trip: UUID
    stop: UUID
    status: str  # arrived, done or skipped
    reason: str = ""  # why, when skipped


@command("routing.stop.update", permission=PLAN, audiences=MANAGE)
def stop_update(ctx: Context, data: Progress) -> dict[str, Any]:
    """Move a stop of the place's trip on: arrived, done, or skipped (saying why)."""
    return shapes.trip(trips.record(ctx, data.trip, data.stop, data.status, data.reason, place=ctx.container.id))


OPERATIONS = [trip_plan, trip_update, trip_list, trip_show, trip_start, trip_cancel, stop_update]
