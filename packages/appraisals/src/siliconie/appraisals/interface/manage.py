"""A place's appraisals, for its HR people (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import cycles, notes
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, PRIVATE = "appraisals.read", "appraisals.manage", "appraisals.plans"
PERMISSIONS = [READ, WRITE, PRIVATE]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class CycleFilter(Page):
    status: str = ""


@query("appraisals.cycle.list", permission=READ, audiences=MANAGE)
def cycle_list(ctx: Context, data: CycleFilter) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().cycles.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.CYCLE_STATUSES else ""),
        data, lambda c: c)
    return {**out, "items": [shapes.cycle(c) for c in out["items"]]}


@query("appraisals.cycle.show", permission=READ, audiences=MANAGE)
def cycle_show(ctx: Context, data: One) -> dict[str, Any]:
    """A cycle with how many reviews it has, how many are sent, and how many have nobody to write them."""
    with refusals():
        return shapes.cycle(cycles.cycle(ctx, data.id), counts=True)


@dataclass
class CycleDetails:
    name: str | None = None
    start_on: date | None = None  # the period reviewed
    end_on: date | None = None
    due_on: date | None = None  # when reviews should be in
    kinds: list[str] | None = None  # self, manager and peer
    questions: list[Any] | None = None  # [{"key", "text", "kind": rating or text}]
    scale: int | None = None  # ratings from 1 to 3, 4, 5 or 10
    people: list[UUID] | None = None  # whom it reviews; none: everyone on the staff


@command("appraisals.cycle.create", permission=WRITE, audiences=MANAGE)
def cycle_create(ctx: Context, data: CycleDetails) -> dict[str, Any]:
    with refusals():
        return shapes.cycle(cycles.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class UpdateCycle(CycleDetails):
    id: UUID


@command("appraisals.cycle.update", permission=WRITE, audiences=MANAGE)
def cycle_update(ctx: Context, data: UpdateCycle) -> dict[str, Any]:
    with refusals():
        return shapes.cycle(cycles.change(ctx, data.id, given_of(data)))


@command("appraisals.cycle.open", permission=WRITE, audiences=MANAGE)
def cycle_open(ctx: Context, data: One) -> dict[str, Any]:
    """Open it: self and manager reviews are made for everyone in it, and their writers are told."""
    with refusals():
        return shapes.cycle(cycles.open_cycle(ctx, data.id), counts=True)


@command("appraisals.cycle.close", permission=WRITE, audiences=MANAGE)
def cycle_close(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.cycle(cycles.close_cycle(ctx, data.id), counts=True)


@dataclass
class ReviewFilter:
    cycle: UUID
    person: UUID | None = None
    kind: str = ""
    status: str = ""


@query("appraisals.review.list", permission=READ, audiences=MANAGE)
def review_list(ctx: Context, data: ReviewFilter) -> dict[str, Any]:
    with refusals():
        c = cycles.cycle(ctx, data.cycle)
    found = store().reviews.of_cycle(c.id, person=data.person, kind=data.kind if data.kind in e.KINDS else "",
                                     status=data.status if data.status in e.REVIEW_STATUSES else "")
    return {"items": shapes.reviews(found, answers=False)}


@query("appraisals.review.show", permission=READ, audiences=MANAGE)
def review_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.review(cycles.seen(ctx, data.id, as_staff=True))


@dataclass
class Assign:
    id: UUID
    reviewer: UUID


@command("appraisals.review.assign", permission=WRITE, audiences=MANAGE)
def review_assign(ctx: Context, data: Assign) -> dict[str, Any]:
    """Give a review to someone else to write, as when a person has no manager."""
    with refusals():
        return shapes.review(cycles.assign(ctx, data.id, data.reviewer))


@dataclass
class Answers:
    id: UUID
    answers: dict[str, Any]
    send: bool = False  # send it: every rating answered, and no changes after


@command("appraisals.review.write", permission=WRITE, audiences=MANAGE)
def review_write(ctx: Context, data: Answers) -> dict[str, Any]:
    """Write a review nobody was found for, or one given to you."""
    with refusals():
        return shapes.review(cycles.save(ctx, data.id, data.answers, as_staff=True, send=data.send))


@dataclass
class Peers:
    cycle: UUID
    person: UUID | None = None  # yourself unless one of your team, or for HR anyone, is named
    peers: list[UUID] | None = None


@command("appraisals.peers.ask", permission=WRITE, audiences=MANAGE)
def peers_ask(ctx: Context, data: Peers) -> dict[str, Any]:
    with refusals():
        return {"items": shapes.reviews(cycles.ask_peers(ctx, data.cycle, data.person, data.peers, as_staff=True),
                                        answers=False)}


@dataclass
class About(Page):
    person: UUID | None = None


@query("appraisals.feedback.list", permission=PRIVATE, audiences=MANAGE)
def feedback_list(ctx: Context, data: About) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().feedbacks.page(ctx.container.id, after, limit, to=data.person),
                  data, lambda f: f)
    return {**out, "items": shapes.feedbacks(out["items"])}


@dataclass
class PlanFilter(Page):
    person: UUID | None = None
    status: str = ""


@query("appraisals.plan.list", permission=PRIVATE, audiences=MANAGE)
def plan_list(ctx: Context, data: PlanFilter) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().plans.page(
        ctx.container.id, after, limit, person=data.person,
        status=data.status if data.status in e.PLAN_STATUSES else ""), data, lambda p: p)
    return {**out, "items": shapes.plans(out["items"])}


@dataclass
class StartPlan:
    person: UUID
    reason: str
    start_on: date
    end_on: date
    items: list[Any]  # what they must do: text, or {"text", "done"}


@command("appraisals.plan.start", permission=PRIVATE, audiences=MANAGE)
def plan_start(ctx: Context, data: StartPlan) -> dict[str, Any]:
    """Start an improvement plan: what someone must do by a day. One open plan per person."""
    with refusals():
        return shapes.plans([notes.start(ctx, data.person, given_of(data, ("person",)), as_staff=True)])[0]


@dataclass
class ChangePlan:
    id: UUID
    items: list[Any] | None = None
    end_on: date | None = None


@command("appraisals.plan.update", permission=PRIVATE, audiences=MANAGE)
def plan_update(ctx: Context, data: ChangePlan) -> dict[str, Any]:
    with refusals():
        return shapes.plans([notes.change(ctx, data.id, given_of(data), as_staff=True)])[0]


@dataclass
class ClosePlan:
    id: UUID
    status: str  # passed, extended, failed or cancelled
    outcome: str


@command("appraisals.plan.close", permission=PRIVATE, audiences=MANAGE)
def plan_close(ctx: Context, data: ClosePlan) -> dict[str, Any]:
    with refusals():
        return shapes.plans([notes.close(ctx, data.id, data.status, data.outcome, as_staff=True)])[0]


OPERATIONS = [cycle_list, cycle_show, cycle_create, cycle_update, cycle_open, cycle_close, review_list, review_show,
              review_assign, review_write, peers_ask, feedback_list, plan_list, plan_start, plan_update, plan_close]
