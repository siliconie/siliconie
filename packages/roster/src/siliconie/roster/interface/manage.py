"""Roster for a place's staff (``manage``): who is on the crew, what they can do, and when they work."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import crew
from . import shapes

MANAGE = ["manage"]
KEEP = "roster.manage"
READ = "roster.read"
PERMISSIONS = [KEEP, READ]


@dataclass
class Listing:
    skill: str = ""
    inactive: bool = False


@query("roster.crew.list", permission=READ, audiences=MANAGE)
def crew_list(ctx: Context, data: Listing) -> list[dict[str, Any]]:
    """The place's crew by name, or those with a skill; people taken off it only when asked."""
    return [shapes.crew(c) for c in crew.of_place(ctx.container.id, data.skill, inactive=data.inactive)]


@dataclass
class Add:
    person: UUID
    name: str = ""
    phone: str = ""
    skills: list[str] = field(default_factory=list)


@command("roster.crew.add", permission=KEEP, audiences=MANAGE)
def crew_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Put a member of the place on its crew, with what they can do (driver, captain, loader...)."""
    return shapes.crew(crew.add(ctx.container.id, data.person, {"name": data.name, "phone": data.phone,
                                                                 "skills": data.skills}))


@dataclass
class Change:
    id: UUID
    name: str | None = None
    phone: str | None = None
    skills: list[str] | None = None
    active: bool | None = None  # false takes them off the crew; their record and shifts stay


@command("roster.crew.update", permission=KEEP, audiences=MANAGE)
def crew_update(ctx: Context, data: Change) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    return shapes.crew(crew.change(data.id, given, ctx.container.id))


@dataclass
class Plan:
    crew: UUID
    starts_at: datetime
    ends_at: datetime
    asset: UUID | None = None
    note: str = ""


@command("roster.shift.add", permission=KEEP, audiences=MANAGE)
def shift_add(ctx: Context, data: Plan) -> dict[str, Any]:
    """Give a crew member a shift (at most 24 hours, not overlapping another), maybe with an asset they use."""
    return shapes.shift(crew.add_shift(ctx.container.id, data.crew, data.starts_at, data.ends_at, asset=data.asset,
                                       note=data.note))


@dataclass
class Between:
    start: datetime
    end: datetime
    crew: UUID | None = None


@query("roster.shift.list", permission=READ, audiences=MANAGE)
def shift_list(ctx: Context, data: Between) -> list[dict[str, Any]]:
    """Shifts in a time, earliest first, for the whole crew or one of them."""
    return [shapes.shift(x) for x in crew.shifts(ctx.container.id, data.start, data.end,
                                                   [data.crew] if data.crew else None)]


@dataclass
class ById:
    id: UUID


@command("roster.shift.cancel", permission=KEEP, audiences=MANAGE)
def shift_cancel(ctx: Context, data: ById) -> dict[str, Any]:
    return shapes.shift(crew.cancel_shift(data.id, ctx.container.id))


OPERATIONS = [crew_list, crew_add, crew_update, shift_add, shift_list, shift_cancel]
