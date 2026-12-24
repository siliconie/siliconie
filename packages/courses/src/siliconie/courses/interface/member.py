"""Learning (``member``): the courses on offer, enrolling, the outline with what is done and open, a lesson, and
marking it done."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, command, query

from ..application import learning
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
LEARN = "courses.learn"
PERMISSIONS = [LEARN]


@dataclass
class Nothing:
    pass


@query("courses.catalog", permission=LEARN, audiences=MEMBER)
def catalog(ctx: Context, data: Nothing) -> dict[str, Any]:
    if not containers.is_member(ctx.actor.id, ctx.container.id, through_ancestors=True):
        return {"items": []}
    out = []
    for c in store().courses.of(ctx.container.id, status=e.PUBLISHED):
        x = store().learners.find(c.id, ctx.actor.id)
        out.append({**shapes.course(c), "enrolled": bool(x and x.status != e.LEFT),
                    "progress": learning.progress(c, x) if x else None})
    return {"items": out}


@dataclass
class One:
    id: UUID


@command("courses.enrol", permission=LEARN, audiences=MEMBER)
def enrol(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        x = learning.enrol(ctx, data.id)
    return shapes.outline(store().courses.get(x.course_id), x)


@query("courses.outline", permission=LEARN, audiences=MEMBER)
def outline(ctx: Context, data: One) -> dict[str, Any]:
    """A course one is enrolled in: units and lessons, each done, open or locked, and progress."""
    with refusals():
        c, x = learning.mine(ctx, data.id)
    return shapes.outline(c, x)


@query("courses.lesson", permission=LEARN, audiences=MEMBER)
def lesson(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        x, _, state = learning.open_lesson(ctx, data.id)
    return {**shapes.lesson(x), "state": state}


@command("courses.done", permission=LEARN, audiences=MEMBER)
def done(ctx: Context, data: One) -> dict[str, Any]:
    """Mark a lesson done. A quiz lesson is done by passing its quiz."""
    with refusals():
        x = learning.finish(ctx, data.id)
    return shapes.outline(store().courses.get(x.course_id), x)


@command("courses.leave", permission=LEARN, audiences=MEMBER)
def leave(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        x = learning.leave(ctx, data.id)
    return {"status": x.status}


@query("courses.mine", permission=LEARN, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    out = []
    for x in store().learners.of_person(ctx.container.id, ctx.actor.id):
        c = store().courses.get(x.course_id)
        out.append({**shapes.course(c), "progress": learning.progress(c, x)})
    return {"items": out}


OPERATIONS = [catalog, enrol, outline, lesson, done, leave, mine]
