"""Schedules for a place's staff (``manage``): its timetables, their departures, and departures by hand."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import timetables
from . import shapes

MANAGE = ["manage"]
KEEP = "schedules.manage"
READ = "schedules.read"
PERMISSIONS = [KEEP, READ]


@query("schedules.timetable.list", permission=READ, audiences=MANAGE)
def timetable_list(ctx: Context) -> list[dict[str, Any]]:
    return [shapes.timetable(t) for t in timetables.store().timetables.of(ctx.container.id)]


@dataclass
class Create:
    service: str  # such as freight.sea, ferry.passenger
    name: str
    origin: dict[str, Any]
    destination: dict[str, Any]
    weekdays: list[int]  # 0 Monday .. 6 Sunday
    times: list[str]  # "08:30", in the time zone
    time_zone: str = "Africa/Dar_es_Salaam"
    minutes: int = 0
    capacity: dict[str, Any] = field(default_factory=dict)  # kg, m3, seats
    asset: UUID | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    public: bool = False


@command("schedules.timetable.create", permission=KEEP, audiences=MANAGE)
def timetable_create(ctx: Context, data: Create) -> dict[str, Any]:
    """A service the place runs on set days and times, how long a run takes, and how much each can carry.
    ``public`` lets anyone find its departures."""
    return shapes.timetable(timetables.add(ctx.container.id, vars(data)))


@dataclass
class Change:
    id: UUID
    name: str | None = None
    weekdays: list[int] | None = None
    times: list[str] | None = None
    minutes: int | None = None
    capacity: dict[str, Any] | None = None
    ends_on: date | None = None
    public: bool | None = None
    active: bool | None = None


@command("schedules.timetable.update", permission=KEEP, audiences=MANAGE)
def timetable_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a timetable; departures already made keep their times and what is held on them."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    return shapes.timetable(timetables.change(data.id, given, ctx.container.id))


@dataclass
class Range:
    start: date
    end: date
    service: str = ""


@query("schedules.departure.list", permission=READ, audiences=MANAGE)
def departure_list(ctx: Context, data: Range) -> list[dict[str, Any]]:
    """The place's departures on these days (at most 62), with what each can still carry."""
    found = timetables.departures(data.start, data.end, place=ctx.container.id, service=data.service)
    return [shapes.departure(d) for d in found]


@dataclass
class OneOff:
    service: str
    origin: dict[str, Any]
    destination: dict[str, Any]
    departs_at: datetime
    arrives_at: datetime
    capacity: dict[str, Any] = field(default_factory=dict)
    public: bool = False
    note: str = ""
    time_zone: str = "Africa/Dar_es_Salaam"


@command("schedules.departure.create", permission=KEEP, audiences=MANAGE)
def departure_create(ctx: Context, data: OneOff) -> dict[str, Any]:
    """A run outside any timetable."""
    return shapes.departure(timetables.add_departure(ctx.container.id, vars(data)))


@dataclass
class Status:
    id: UUID
    status: str  # cancelled, departed, or scheduled again
    note: str = ""


@command("schedules.departure.update", permission=KEEP, audiences=MANAGE)
def departure_update(ctx: Context, data: Status) -> dict[str, Any]:
    """Cancel a departure, or say it left: either stops new bookings on it."""
    return shapes.departure(timetables.set_status(data.id, data.status, ctx.container.id, data.note))


OPERATIONS = [timetable_list, timetable_create, timetable_update, departure_list, departure_create,
              departure_update]
