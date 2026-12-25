"""Groups (``member``): members of the place find groups, join and leave them; a group's leaders and assistants
run their own group: its people, requests, meetings and who keeps missing."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import working
from ..application.ports import people, refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import manage, shapes

MEMBER = ["member"]
TAKE_PART = "groups.take_part"
PERMISSIONS = [TAKE_PART]


def _in_place(ctx: Context) -> None:
    if not people().in_place(ctx.container.id, ctx.actor.id):
        raise Refused("no_such_group")


def _led(ctx: Context, key: Any) -> e.Group:
    _in_place(ctx)
    g = working.group(ctx, key)
    if not working.leads(ctx, g):
        raise Refused("not_your_group")
    return g


@dataclass
class Nothing:
    pass


@query("groups.list", permission=TAKE_PART, audiences=MEMBER)
def open_groups(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The groups one can join here, and one's own."""
    if not people().in_place(ctx.container.id, ctx.actor.id):
        return {"items": []}
    mine = {m.group_id: m for m in store().members.of_person(ctx.container.id, ctx.actor.id)}
    out = []
    for g in store().groups.of(ctx.container.id):
        m = mine.get(g.id)
        if g.status == e.ACTIVE and (g.joining != e.CLOSED or (m and m.status == e.ACTIVE)):
            out.append({**shapes.group(g), "mine": shapes.member(m) if m else None})
    return {"items": out}


@dataclass
class One:
    id: UUID


@command("groups.join", permission=TAKE_PART, audiences=MEMBER)
def join(ctx: Context, data: One) -> dict[str, Any]:
    """Join an open group, or ask to join one by request."""
    with refusals():
        _in_place(ctx)
        return shapes.member(working.join(ctx, data.id))


@command("groups.leave", permission=TAKE_PART, audiences=MEMBER)
def leave(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        _in_place(ctx)
        return shapes.member(working.remove(ctx, data.id, ctx.actor.id))


@query("groups.led.show", permission=TAKE_PART, audiences=MEMBER)
def led_show(ctx: Context, data: One) -> dict[str, Any]:
    """A group one leads: its people, requests to join and figures."""
    with refusals():
        g = _led(ctx, data.id)
    return {**shapes.group(g, figures=True),
            "people": [shapes.member(m) for m in store().members.of(g.id) if m.status in (e.ACTIVE, e.REQUESTED)]}


@dataclass
class Answer:
    group: UUID
    person: UUID
    accept: bool


@command("groups.led.answer", permission=TAKE_PART, audiences=MEMBER)
def led_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    with refusals():
        _led(ctx, data.group)
        return shapes.member(working.answer(ctx, data.group, data.person, data.accept))


@dataclass
class Add:
    group: UUID
    person: UUID


@command("groups.led.add", permission=TAKE_PART, audiences=MEMBER)
def led_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Leaders add people of the place as members."""
    with refusals():
        _led(ctx, data.group)
        return shapes.member(working.add(ctx, data.group, data.person, e.MEMBER))


@command("groups.led.meeting.record", permission=TAKE_PART, audiences=MEMBER)
def led_record(ctx: Context, data: manage.Record) -> dict[str, Any]:
    with refusals():
        _led(ctx, data.group)
        return shapes.meeting(working.record(ctx, data.group, {k: v for k, v in vars(data).items() if k != "group"}))


@query("groups.led.missing", permission=TAKE_PART, audiences=MEMBER)
def led_missing(ctx: Context, data: manage.Missing) -> dict[str, Any]:
    with refusals():
        g = _led(ctx, data.group)
    return {"items": working.missing(g, max(1, min(data.times, 20)))}


OPERATIONS = [open_groups, join, leave, led_show, led_answer, led_add, led_record, led_missing]
