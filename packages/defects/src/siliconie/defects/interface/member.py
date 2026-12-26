"""Defects (``member``): anyone at a place raises defects; whoever is given one fixes it or disputes it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import snagging
from ..application.ports import refusals, store
from . import shapes
from .manage import Raise, given

MEMBER = ["member"]
MINE = "defects.mine"
PERMISSIONS = [MINE]


@command("defects.mine.raise", permission=MINE, audiences=MEMBER)
def mine_raise(ctx: Context, data: Raise) -> dict[str, Any]:
    with refusals():
        return shapes.defect(snagging.raise_defect(ctx, given(data)))


@dataclass
class Nothing:
    pass


@query("defects.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Defects one raised here or was given to fix."""
    me = ctx.actor.id
    return {"items": [{**shapes.defect(d, snagging.overdue(ctx, d)), "mine_to_fix": d.assignee_id == me}
                      for d in store().defects.of_person(ctx.container.id, me)]}


@dataclass
class Fix:
    id: UUID
    note: str
    photos: list[str] | None = None


@command("defects.mine.fix", permission=MINE, audiences=MEMBER)
def mine_fix(ctx: Context, data: Fix) -> dict[str, Any]:
    with refusals():
        return shapes.defect(snagging.my_fix(ctx, data.id, data.note, data.photos))


@dataclass
class Dispute:
    id: UUID
    reason: str


@command("defects.mine.dispute", permission=MINE, audiences=MEMBER)
def mine_dispute(ctx: Context, data: Dispute) -> dict[str, Any]:
    """Say a defect given to one isn't one's to fix, and why."""
    with refusals():
        return shapes.defect(snagging.dispute(ctx, data.id, data.reason))


OPERATIONS = [mine_raise, mine_list, mine_fix, mine_dispute]
