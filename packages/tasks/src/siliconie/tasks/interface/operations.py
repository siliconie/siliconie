"""The work behind both audiences: staff (``manage``) see every task in the place; others (``member``) the tasks they
do and those in things whose package lets them in (a project they belong to)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, page_of

from ..application import work
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes


@dataclass
class Listing(Page):
    scope_kind: str = ""  # tasks in something ("projects.project"), with scope_id
    scope_id: UUID | None = None
    group: UUID | None = None
    assignee: UUID | None = None
    status: str = ""  # one status, or "open" for todo, doing and review
    parent: UUID | None = None  # the tasks under one task
    top: bool = False  # only tasks not under another
    overdue: bool = False
    tag: str = ""


def listing(ctx: Context, data: Listing, *, staff: bool, mine: bool = False) -> dict[str, Any]:
    with refusals():
        if data.status and data.status != "open" and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_task_status")
        if data.scope_kind or not mine:
            if data.scope_kind or not staff:
                work.may_scope(ctx, data.scope_kind, data.scope_id, write=False, staff=staff)
        parent = None
        if data.parent:
            parent = work.get(ctx, data.parent, staff=staff).id
    statuses = list(e.OPEN) if data.status == "open" else [data.status] if data.status else []
    out = page_of(ctx, lambda after, limit: store().tasks.page(
        ctx.container.id, after, limit, scope_kind=data.scope_kind, scope_id=data.scope_id, group_id=data.group,
        assignee=ctx.actor.id if mine else data.assignee, statuses=statuses, parent=parent, top=data.top,
        due_before=work.today() if data.overdue else None, tag=data.tag.strip().lower()), data, lambda t: t)
    return {**out, "items": shapes.many(out["items"])}


@dataclass
class Board:
    scope_kind: str = ""
    scope_id: UUID | None = None


def board(ctx: Context, data: Board, *, staff: bool) -> dict[str, Any]:
    """Tasks in something as columns by status, in their order on the board (the 200 newest of each)."""
    with refusals():
        work.may_scope(ctx, data.scope_kind, data.scope_id, write=False, staff=staff)
    columns = []
    for status in e.STATUSES:
        found = store().tasks.page(ctx.container.id, None, 200, scope_kind=data.scope_kind, scope_id=data.scope_id,
                                   statuses=[status], top=True)
        found.sort(key=lambda t: (t.position, str(t.id)))
        columns.append({"status": status, "tasks": shapes.many(found)})
    counts = store().tasks.counts(ctx.container.id, data.scope_kind, data.scope_id) if data.scope_kind else {}
    return {"columns": columns, "counts": counts}


@dataclass
class One:
    id: UUID


def show(ctx: Context, data: One, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.task(work.get(ctx, data.id, staff=staff))


@dataclass
class Create:
    title: str
    description: str = ""
    scope_kind: str = ""
    scope_id: UUID | None = None
    group_id: UUID | None = None
    parent: UUID | None = None  # make it a subtask (it joins its parent's scope)
    priority: str = e.MEDIUM
    assignees: list[UUID] = field(default_factory=list)
    start_on: date | None = None
    due_on: date | None = None
    checklist: list[Any] = field(default_factory=list)  # texts, or {"text", "done"}
    tags: list[str] = field(default_factory=list)
    estimate_hours: Decimal | None = None


def create(ctx: Context, data: Create, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.task(work.create(ctx, vars(data), staff=staff))


@dataclass
class Update:
    id: UUID
    title: str | None = None
    description: str | None = None
    status: str | None = None
    priority: str | None = None
    assignees: list[UUID] | None = None
    start_on: date | None = None
    due_on: date | None = None
    clear: list[str] = field(default_factory=list)  # fields to empty: start_on, due_on, estimate_hours, group_id
    checklist: list[Any] | None = None  # the whole list; items keep their id
    tags: list[str] | None = None
    estimate_hours: Decimal | None = None
    group_id: UUID | None = None
    position: int | None = None


def update(ctx: Context, data: Update, *, staff: bool) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k not in ("id", "clear") and v is not None}
    for k in data.clear:
        if k in ("start_on", "due_on", "estimate_hours", "group_id"):
            given[k] = None
    with refusals():
        return shapes.task(work.update(ctx, data.id, given, staff=staff))


def remove(ctx: Context, data: One, *, staff: bool) -> dict[str, Any]:
    with refusals():
        work.remove(ctx, data.id, staff=staff)
    return {"removed": True}


@dataclass
class Needs:
    id: UUID
    needs: UUID


def link(ctx: Context, data: Needs, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.task(work.link(ctx, data.id, data.needs, staff=staff))


def unlink(ctx: Context, data: Needs, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.task(work.unlink(ctx, data.id, data.needs, staff=staff))


@dataclass
class Log:
    task: UUID
    minutes: int
    on: date | None = None
    note: str = ""
    billable: bool = False
    person: UUID | None = None  # staff may log for someone else


def log(ctx: Context, data: Log, *, staff: bool) -> dict[str, Any]:
    with refusals():
        return shapes.entry(work.log(ctx, data.task, data.minutes, on=data.on, note=data.note,
                                     billable=data.billable, person=data.person, staff=staff))


def unlog(ctx: Context, data: One, *, staff: bool) -> dict[str, Any]:
    with refusals():
        work.unlog(ctx, data.id, staff=staff)
    return {"removed": True}
