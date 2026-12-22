"""A place's goals, for the people who run it (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import progress, setting
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "goals.read", "goals.manage"
PERMISSIONS = [READ, WRITE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class Filter(Page):
    person: UUID | None = None
    place_only: bool = False  # only the place's own goals, not people's
    status: str = ""
    parent: UUID | None = None


@query("goals.goal.list", permission=READ, audiences=MANAGE)
def goal_list(ctx: Context, data: Filter) -> dict[str, Any]:
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_goal_status")
    out = page_of(ctx, lambda after, limit: store().goals.page(
        ctx.container.id, after, limit, person=data.person, place_only=data.place_only,
        statuses=[data.status] if data.status else [], parent=data.parent), data, lambda g: g)
    return {**out, "items": shapes.goals(out["items"])}


@query("goals.goal.show", permission=READ, audiences=MANAGE)
def goal_show(ctx: Context, data: One) -> dict[str, Any]:
    """A goal with its measures, the goals under it, and its last check-ins."""
    with refusals():
        return shapes.full(setting.goal(ctx, data.id))


@dataclass
class Details:
    title: str | None = None
    description: str | None = None
    parent: UUID | None = None  # a goal here or in a place above that this serves
    start_on: date | None = None
    due_on: date | None = None
    visibility: str | None = None  # private (the person, their manager and HR) or place (every member)
    weight: Decimal | None = None  # how much it counts toward its parent
    manual: bool | None = None  # progress set by hand at check-ins


@dataclass(kw_only=True)
class Create(Details):
    person: UUID | None = None  # whose goal; none: the place's own
    draft: bool = False  # keep it a draft instead of agreeing it


@command("goals.goal.create", permission=WRITE, audiences=MANAGE)
def goal_create(ctx: Context, data: Create) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.create(ctx, given_of(data), as_staff=True)])[0]


@dataclass(kw_only=True)
class Update(Details):
    id: UUID


@command("goals.goal.update", permission=WRITE, audiences=MANAGE)
def goal_update(ctx: Context, data: Update) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.change(ctx, data.id, given_of(data), as_staff=True)])[0]


@command("goals.goal.agree", permission=WRITE, audiences=MANAGE)
def goal_agree(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.agree(ctx, data.id, as_staff=True)])[0]


@dataclass
class Back:
    id: UUID
    note: str


@command("goals.goal.send_back", permission=WRITE, audiences=MANAGE)
def goal_send_back(ctx: Context, data: Back) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.send_back(ctx, data.id, data.note, as_staff=True)])[0]


@dataclass
class Close:
    id: UUID
    status: str  # done, missed, dropped, or active to reopen it


@command("goals.goal.close", permission=WRITE, audiences=MANAGE)
def goal_close(ctx: Context, data: Close) -> dict[str, Any]:
    with refusals():
        return shapes.goals([setting.close(ctx, data.id, data.status, as_staff=True)])[0]


@command("goals.goal.remove", permission=WRITE, audiences=MANAGE)
def goal_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        setting.remove(ctx, data.id, as_staff=True)
    return {"removed": True}


@dataclass
class MeasureDetails:
    title: str | None = None
    kind: str | None = None  # number, or done for something done or not
    start: Decimal | None = None
    target: Decimal | None = None
    current: Decimal | None = None
    unit: str | None = None  # such as TZS, %, or customers
    weight: Decimal | None = None


@dataclass(kw_only=True)
class AddMeasure(MeasureDetails):
    goal: UUID


@dataclass(kw_only=True)
class ChangeMeasure(MeasureDetails):
    goal: UUID
    id: UUID


@dataclass
class MeasureOf:
    goal: UUID
    id: UUID


def measure_ops(as_staff: bool, read: str, write: str, audiences: list[str], prefix: str) -> list[Any]:
    """Adding, changing and removing a goal's measures, and checking in, for staff or members alike."""

    @command(f"{prefix}.measure.add", permission=write, audiences=audiences)
    def measure_add(ctx: Context, data: AddMeasure) -> dict[str, Any]:
        """Add a measure, at most ten, while the goal is open (a member's own: while a draft)."""
        with refusals():
            g = setting.goal(ctx, data.goal)
            return shapes.measure(progress.add_measure(g, setting.role(ctx, g, as_staff=as_staff),
                                                       given_of(data, ("goal",))))

    @command(f"{prefix}.measure.update", permission=write, audiences=audiences)
    def measure_update(ctx: Context, data: ChangeMeasure) -> dict[str, Any]:
        with refusals():
            g = setting.goal(ctx, data.goal)
            return shapes.measure(progress.change_measure(g, setting.role(ctx, g, as_staff=as_staff), data.id,
                                                          given_of(data, ("goal", "id"))))

    @command(f"{prefix}.measure.remove", permission=write, audiences=audiences)
    def measure_remove(ctx: Context, data: MeasureOf) -> dict[str, Any]:
        with refusals():
            g = setting.goal(ctx, data.goal)
            progress.remove_measure(g, setting.role(ctx, g, as_staff=as_staff), data.id)
        return {"removed": True}

    @command(f"{prefix}.checkin", permission=write, audiences=audiences)
    def checkin(ctx: Context, data: Checkin) -> dict[str, Any]:
        """Say where an active goal stands: measures' values, progress if set by hand, how sure, and a note."""
        with refusals():
            g = setting.goal(ctx, data.goal)
            setting.role(ctx, g, as_staff=as_staff)
            progress.check_in(ctx, g, given_of(data, ("goal",)))
            return shapes.full(store().goals.get(g.id))

    return [measure_add, measure_update, measure_remove, checkin]


@dataclass
class Checkin:
    goal: UUID
    values: list[Any] | None = None  # [{"measure", "value"}]
    progress: Decimal | None = None
    confidence: str = ""  # on_track, at_risk or off_track
    note: str = ""


@query("goals.tree.show", permission=READ, audiences=MANAGE)
def tree_show(ctx: Context) -> dict[str, Any]:
    """The place's open goals as a tree: its own at the top, people's and teams' under what they serve."""
    found = store().goals.page(ctx.container.id, None, 2000, statuses=[e.ACTIVE, e.DONE, e.MISSED])
    shown = {g["id"]: {**g, "under": []} for g in shapes.goals(found)}
    top = []
    for g in shown.values():
        (shown[g["parent"]]["under"] if g["parent"] in shown else top).append(g)
    return {"items": top}


OPERATIONS = [goal_list, goal_show, goal_create, goal_update, goal_agree, goal_send_back, goal_close, goal_remove,
              *measure_ops(True, READ, WRITE, MANAGE, "goals"), tree_show]
