"""Inspections (``member``): someone given actions sees them and says when they are done."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import inspecting
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
MINE = "inspections.mine"
PERMISSIONS = [MINE]


@dataclass
class Nothing:
    pass


@query("inspections.mine.actions", permission=MINE, audiences=MEMBER)
def mine_actions(ctx: Context, data: Nothing) -> dict[str, Any]:
    """One's own open actions at this place, soonest due first."""
    rows = store().actions.of_owner(ctx.actor.id, ctx.container.id)
    return {"items": [shapes.action(a, inspecting.overdue(ctx, a)) for a in rows]}


@dataclass
class Note:
    id: UUID
    note: str


@command("inspections.mine.done", permission=MINE, audiences=MEMBER)
def mine_done(ctx: Context, data: Note) -> dict[str, Any]:
    with refusals():
        return shapes.action(inspecting.my_done(ctx, data.id, data.note))


OPERATIONS = [mine_actions, mine_done]
