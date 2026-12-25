"""Groups (``manage``): the place's staff set up groups, add and remove people, answer requests, record meetings
and see who keeps missing."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import working
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "groups.read", "groups.manage"
PERMISSIONS = [READ, WRITE]
GROUP_FIELDS = ("name", "kind", "parent", "description", "meets", "location", "joining", "capacity", "status")


@dataclass
class Nothing:
    pass


@query("groups.group.list", permission=READ, audiences=MANAGE)
def group_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.group(g, figures=True) for g in store().groups.of(ctx.container.id)]}


@dataclass
class GroupSet:
    id: UUID | None = None  # none: a new group
    name: str | None = None
    kind: str | None = None  # such as cell, choir, youth, committee
    parent: UUID | None = None
    description: str | None = None
    meets: str | None = None
    location: str | None = None
    joining: str | None = None  # open, request or closed
    capacity: int | None = None
    status: str | None = None  # active or archived


@command("groups.group.set", permission=WRITE, audiences=MANAGE)
def group_set(ctx: Context, data: GroupSet) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in GROUP_FIELDS if getattr(data, k) is not None}
        return shapes.group(working.set_group(ctx, data.id, given))


@dataclass
class One:
    id: UUID


@query("groups.group.show", permission=READ, audiences=MANAGE)
def group_show(ctx: Context, data: One) -> dict[str, Any]:
    """A group with its members, its requests to join and its figures."""
    with refusals():
        g = working.group(ctx, data.id)
    return {**shapes.group(g, figures=True),
            "people": [shapes.member(m) for m in store().members.of(g.id) if m.status in (e.ACTIVE, e.REQUESTED)]}


@dataclass
class Person:
    group: UUID
    person: UUID
    role: str = e.MEMBER  # leader, assistant or member


@command("groups.member.add", permission=WRITE, audiences=MANAGE)
def member_add(ctx: Context, data: Person) -> dict[str, Any]:
    with refusals():
        return shapes.member(working.add(ctx, data.group, data.person, data.role))


@command("groups.member.role", permission=WRITE, audiences=MANAGE)
def member_role(ctx: Context, data: Person) -> dict[str, Any]:
    with refusals():
        return shapes.member(working.set_role(ctx, data.group, data.person, data.role))


@dataclass
class Leave:
    group: UUID
    person: UUID
    note: str = ""


@command("groups.member.remove", permission=WRITE, audiences=MANAGE)
def member_remove(ctx: Context, data: Leave) -> dict[str, Any]:
    with refusals():
        return shapes.member(working.remove(ctx, data.group, data.person, data.note))


@dataclass
class Answer:
    group: UUID
    person: UUID
    accept: bool


@command("groups.request.answer", permission=WRITE, audiences=MANAGE)
def request_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    with refusals():
        return shapes.member(working.answer(ctx, data.group, data.person, data.accept))


@dataclass
class Record:
    group: UUID
    held_on: date | None = None
    title: str = ""
    location: str = ""
    adults: int | None = None
    children: int | None = None
    visitors: int | None = None
    notes: str = ""
    attendance: dict[str, str] | None = None  # person -> present, absent or excused; others count as absent


@command("groups.meeting.record", permission=WRITE, audiences=MANAGE)
def meeting_record(ctx: Context, data: Record) -> dict[str, Any]:
    with refusals():
        return shapes.meeting(working.record(ctx, data.group, {k: v for k, v in vars(data).items() if k != "group"}))


@dataclass
class Correct:
    id: UUID
    attendance: dict[str, str]


@command("groups.meeting.correct", permission=WRITE, audiences=MANAGE)
def meeting_correct(ctx: Context, data: Correct) -> dict[str, Any]:
    with refusals():
        return shapes.meeting(working.correct(ctx, data.id, data.attendance))


@dataclass
class OfGroup:
    group: UUID


@query("groups.meeting.list", permission=READ, audiences=MANAGE)
def meeting_list(ctx: Context, data: OfGroup) -> dict[str, Any]:
    with refusals():
        g = working.group(ctx, data.group)
    return {"items": [shapes.meeting(x) for x in store().meetings.of(g.id)]}


@dataclass
class Missing:
    group: UUID
    times: int = 3


@query("groups.missing", permission=READ, audiences=MANAGE)
def missing(ctx: Context, data: Missing) -> dict[str, Any]:
    """Members who missed each of the group's last few meetings, to follow up."""
    with refusals():
        g = working.group(ctx, data.group)
    return {"items": working.missing(g, max(1, min(data.times, 20)))}


OPERATIONS = [group_list, group_set, group_show, member_add, member_role, member_remove, request_answer,
              meeting_record, meeting_correct, meeting_list, missing]
