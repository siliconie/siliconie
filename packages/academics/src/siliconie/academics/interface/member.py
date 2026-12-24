"""What a teacher sees of their own work in a place (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, query

from ..application import classes
from ..application.ports import refusals, store
from . import shapes

MEMBER = ["member"]
OWN = "academics.mine"
PERMISSIONS = [OWN]


@dataclass
class Nothing:
    pass


@query("academics.mine", permission=OWN, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The classes someone leads here, and the subjects they teach, class by class."""
    me = ctx.actor.id
    led = store().classes.led_by(me, ctx.container.id)
    taught = [t for t in store().teachings.by_teacher(me)]
    groups = {c.id: c for c in store().classes.many({t.class_id for t in taught})}
    taught = [t for t in taught if t.class_id in groups and groups[t.class_id].container_id == ctx.container.id]
    return {"class_teacher_of": shapes.classes(led), "teaches": [
        {**row, "class_name": groups[row["class"]].name} for row in shapes.teachings(taught)]}


@dataclass
class One:
    id: UUID


@query("academics.mine.class", permission=OWN, audiences=MEMBER)
def mine_class(ctx: Context, data: One) -> dict[str, Any]:
    """A class someone leads or teaches in, with its subjects and teachers."""
    with refusals():
        c = classes.class_group(ctx, data.id)
    me = ctx.actor.id
    if c.teacher_id != me and not any(t.teacher_id == me for t in store().teachings.of(c.id)):
        raise Forbidden(code="not_your_class")
    return shapes.full_class(c)


OPERATIONS = [mine, mine_class]
