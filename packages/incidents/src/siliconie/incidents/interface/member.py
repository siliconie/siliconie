"""Incidents (``member``): anyone at a place reports what happened, follows their reports, and finishes actions
given to them."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import handling
from ..application.ports import refusals, store
from . import shapes
from .manage import Report, given

MEMBER = ["member"]
MINE = "incidents.mine"
PERMISSIONS = [MINE]


@command("incidents.mine.report", permission=MINE, audiences=MEMBER)
def mine_report(ctx: Context, data: Report) -> dict[str, Any]:
    """Report an incident or a near miss at this place."""
    with refusals():
        return shapes.incident(handling.report(ctx, given(data)), full=False)


@dataclass
class Nothing:
    pass


@query("incidents.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """What one reported here, and how it stands."""
    return {"items": [shapes.incident(i, full=False) for i in handling.mine(ctx)]}


@query("incidents.mine.actions", permission=MINE, audiences=MEMBER)
def mine_actions(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Actions given to one after incidents here, still to do."""
    me = str(ctx.actor.id)
    out = []
    for i in store().incidents.of(ctx.container.id, status="investigating", kind=None, start=None, end=None):
        out += [{**a, "incident": i.id, "number": i.number} for a in i.actions
                if a["owner"] == me and not a["done_at"]]
    return {"items": sorted(out, key=lambda a: (a["due_on"] or "9999", a["title"]))}


@dataclass
class Finish:
    id: UUID
    action: UUID
    note: str


@command("incidents.mine.done", permission=MINE, audiences=MEMBER)
def mine_done(ctx: Context, data: Finish) -> dict[str, Any]:
    with refusals():
        i = handling.finish_action(ctx, data.id, data.action, data.note, own=True)
        return {"id": i.id, "action": data.action, "done": True}


OPERATIONS = [mine_report, mine_list, mine_actions, mine_done]
