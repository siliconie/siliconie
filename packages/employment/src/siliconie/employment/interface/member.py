"""What staff see of their own employment (``member``): their record, contracts and warnings, the people they
manage, and their emergency contact to keep up to date."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import papers, staff
from ..application.ports import refusals, store
from ..domain.errors import Refused
from . import shapes

MEMBER = ["member"]
OWN = "employment.own"
PERMISSIONS = [OWN]


def _mine(ctx: Context) -> Any:
    found = store().employees.of_person(ctx.container.id, ctx.actor.id)
    if found is None:
        raise Refused("no_such_employee")
    return found


@query("employment.me.show", permission=OWN, audiences=MEMBER)
def me_show(ctx: Context) -> dict[str, Any]:
    """Your staff record here, in full: details, employments, contracts, history and warnings."""
    with refusals():
        return shapes.record(_mine(ctx), private=True)


@dataclass
class Emergency:
    emergency_name: str | None = None
    emergency_phone: str | None = None
    work_phone: str | None = None


@command("employment.me.update", permission=OWN, audiences=MEMBER)
def me_update(ctx: Context, data: Emergency) -> dict[str, Any]:
    with refusals():
        x = _mine(ctx)
        given = {k: v for k, v in vars(data).items() if v is not None}
        return shapes.record(staff.update(ctx, x.id, given), private=True)


@dataclass
class One:
    id: UUID


@command("employment.warning.acknowledge", permission=OWN, audiences=MEMBER)
def warning_acknowledge(ctx: Context, data: One) -> dict[str, Any]:
    """Say you have read a warning you were given."""
    with refusals():
        return shapes.warnings([papers.acknowledge(ctx, data.id)])[0]


@query("employment.me.team", permission=OWN, audiences=MEMBER)
def me_team(ctx: Context) -> dict[str, Any]:
    """The people you manage here: their positions and work contacts."""
    found = store().employments.managed_by(ctx.container.id, ctx.actor.id)
    people = {x.id: x for x in store().employees.many({m.employee_id for m in found})}
    shown = shapes.employees(list(people.values()))
    return {"items": shown}


OPERATIONS = [me_show, me_update, warning_acknowledge, me_team]
