"""A place's activities, for its staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import activities
from ..application.ports import now, refusals, store
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "activities.read", "activities.manage"
PERMISSIONS = [READ, WRITE]


def _given(data: Any, leave: tuple[str, ...] = ("id", "kind")) -> dict[str, Any]:
    """What was said; the rest stays."""
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class ActivityFilter(Page):
    subject_type: str = ""  # those about one record: give both
    subject_id: str = ""
    mine: bool = False  # those the caller looks after or takes part in
    owner: UUID | None = None
    kind: str = ""
    status: str = ""  # open, done or cancelled; any unless said
    overdue: bool = False  # open ones whose time has passed
    due_before: str = ""  # ISO times
    due_after: str = ""


@query("activities.activity.list", permission=READ, audiences=MANAGE)
def activity_list(ctx: Context, data: ActivityFilter) -> dict[str, Any]:
    """This place's activities, oldest first."""
    at = now()
    with refusals():
        if data.kind:
            rules.kind(data.kind)
        if data.status and data.status not in (e.OPEN, e.DONE, e.CANCELLED):
            raise Rejected("status", "invalid_activity_status")
        before = rules.due(data.due_before) if data.due_before else None
        after = rules.due(data.due_after) if data.due_after else None
        statuses = [e.OPEN] if data.overdue else [data.status] if data.status else []
        if data.overdue:
            before = min(before, at) if before else at
        out = page_of(ctx, lambda cursor, limit: store().activities.page(
            ctx.container.id, cursor, limit, subject_type=data.subject_type, subject_id=data.subject_id,
            owner=data.owner, person=ctx.actor.id if data.mine else None, kind=data.kind, statuses=statuses,
            due_before=before, due_after=after), data, lambda a: a)
    return {**out, "items": shapes.many(ctx, out["items"], at)}


@dataclass
class Counts:
    mine: bool = True  # only the caller's


@query("activities.activity.counts", permission=READ, audiences=MANAGE)
def activity_counts(ctx: Context, data: Counts) -> dict[str, Any]:
    """How many are open, overdue, and due in the next day."""
    return store().activities.counts(ctx.container.id, ctx.actor.id if data.mine else None, now())


@dataclass
class One:
    id: UUID


@query("activities.activity.show", permission=READ, audiences=MANAGE)
def activity_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.many(ctx, [activities.get(ctx, data.id)], now())[0]


@dataclass
class Details:
    title: str | None = None
    notes: str | None = None
    owner: UUID | None = None  # the member who looks after it; the caller unless said
    people: list[UUID] | None = None  # other members taking part
    direction: str | None = None  # a call, email or message: in or out
    due_at: datetime | None = None  # when it is due or takes place, with its time zone
    minutes: int | None = None  # how long
    remind_minutes: int | None = None  # remind the owner this long before


@dataclass
class CreateActivity(Details):
    kind: str = "task"  # call, meeting, visit, email, message, task or note
    subject_type: str = ""  # what it is about, such as contact
    subject_id: str = ""
    done: bool = False  # it already happened: kept done, with its outcome
    outcome: str = ""


@command("activities.activity.create", permission=WRITE, audiences=MANAGE)
def activity_create(ctx: Context, data: CreateActivity) -> dict[str, Any]:
    """Plan one, or record one that happened (``done``). A note is kept done."""
    with refusals():
        return shapes.many(ctx, [activities.create(ctx, data.kind, _given(data, ("kind",)))], now())[0]


@dataclass(kw_only=True)
class UpdateActivity(Details):
    id: UUID


@command("activities.activity.update", permission=WRITE, audiences=MANAGE)
def activity_update(ctx: Context, data: UpdateActivity) -> dict[str, Any]:
    """Change an open one; the rest stays. A new time plans a new reminder."""
    with refusals():
        return shapes.many(ctx, [activities.change(ctx, data.id, _given(data))], now())[0]


@dataclass
class Finish:
    id: UUID
    outcome: str = ""  # what came of it


@command("activities.activity.done", permission=WRITE, audiences=MANAGE)
def activity_done(ctx: Context, data: Finish) -> dict[str, Any]:
    """It happened. Marked done twice, the first stands."""
    with refusals():
        return shapes.many(ctx, [activities.finish(ctx, data.id, data.outcome)], now())[0]


@dataclass
class Cancel:
    id: UUID
    reason: str = ""


@command("activities.activity.cancel", permission=WRITE, audiences=MANAGE)
def activity_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.many(ctx, [activities.cancel(ctx, data.id, data.reason)], now())[0]


@command("activities.activity.reopen", permission=WRITE, audiences=MANAGE)
def activity_reopen(ctx: Context, data: One) -> dict[str, Any]:
    """Open again one done by mistake, or cancelled. A note stays done."""
    with refusals():
        return shapes.many(ctx, [activities.reopen(ctx, data.id)], now())[0]


OPERATIONS = [activity_list, activity_counts, activity_show, activity_create, activity_update, activity_done,
              activity_cancel, activity_reopen]
