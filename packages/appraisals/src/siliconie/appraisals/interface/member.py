"""A member's appraisals (``member``): reviews to write and about them, feedback, and plans; and as a manager,
their team's."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import cycles, notes
from ..application.ports import refusals, store, team_of
from . import shapes
from .manage import Answers, ChangePlan, ClosePlan, One, Peers, StartPlan, given_of

MEMBER = ["member"]
OWN = "appraisals.own"
PERMISSIONS = [OWN]


@query("appraisals.mine.to_write", permission=OWN, audiences=MEMBER)
def mine_to_write(ctx: Context) -> dict[str, Any]:
    """Reviews you have to write in open cycles."""
    return {"items": shapes.reviews(store().reviews.to_write(ctx.container.id, ctx.actor.id), answers=False)}


@query("appraisals.mine.about", permission=OWN, audiences=MEMBER)
def mine_about(ctx: Context) -> dict[str, Any]:
    """Reviews of you that you may see: your self reviews, and your manager's once sent."""
    found = [r for r in store().reviews.about(ctx.container.id, ctx.actor.id)
             if cycles.visible(ctx, r, as_staff=False)]
    return {"items": shapes.reviews(found, answers=False)}


@query("appraisals.review.open", permission=OWN, audiences=MEMBER)
def review_open(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.review(cycles.seen(ctx, data.id, as_staff=False))


@command("appraisals.review.save", permission=OWN, audiences=MEMBER)
def review_save(ctx: Context, data: Answers) -> dict[str, Any]:
    """Keep your answers to a review you write; send it when done."""
    with refusals():
        return shapes.review(cycles.save(ctx, data.id, data.answers, as_staff=False, send=data.send))


@dataclass
class Response:
    id: UUID
    response: str = ""


@command("appraisals.review.acknowledge", permission=OWN, audiences=MEMBER)
def review_acknowledge(ctx: Context, data: Response) -> dict[str, Any]:
    """Say you read your manager's review, and maybe answer it."""
    with refusals():
        return shapes.review(cycles.respond(ctx, data.id, data.response))


@command("appraisals.mine.peers", permission=OWN, audiences=MEMBER)
def mine_peers(ctx: Context, data: Peers) -> dict[str, Any]:
    """Ask up to five peers to review you, or as a manager, one of your team."""
    with refusals():
        return {"items": shapes.reviews(cycles.ask_peers(ctx, data.cycle, data.person, data.peers, as_staff=False),
                                        answers=False)}


@dataclass
class TeamOf:
    cycle: UUID


@query("appraisals.team.reviews", permission=OWN, audiences=MEMBER)
def team_reviews(ctx: Context, data: TeamOf) -> dict[str, Any]:
    """Your team's reviews in a cycle, as their manager: who has sent what."""
    with refusals():
        c = cycles.cycle(ctx, data.cycle)
    team = set(team_of(ctx.container.id, ctx.actor.id))
    found = [r for r in store().reviews.of_cycle(c.id) if r.person_id in team]
    return {"items": shapes.reviews(found, answers=False)}


@dataclass
class Give:
    to: UUID
    kind: str  # praise or suggestion
    text: str
    to_manager: bool = False  # their manager sees it too


@command("appraisals.feedback.give", permission=OWN, audiences=MEMBER)
def feedback_give(ctx: Context, data: Give) -> dict[str, Any]:
    with refusals():
        return shapes.feedbacks([notes.give(ctx, data.to, data.kind, data.text, data.to_manager)])[0]


@dataclass
class Box(Page):
    given: bool = False  # what you gave instead of what you got
    team: bool = False  # as a manager: what your team got that was shared with you


@query("appraisals.feedback.mine", permission=OWN, audiences=MEMBER)
def feedback_mine(ctx: Context, data: Box) -> dict[str, Any]:
    if data.team:
        team = team_of(ctx.container.id, ctx.actor.id)
        fetch = lambda after, limit: store().feedbacks.page(ctx.container.id, after, limit, people=team)  # noqa: E731
    elif data.given:
        fetch = lambda after, limit: store().feedbacks.page(  # noqa: E731
            ctx.container.id, after, limit, given_by=ctx.actor.id)
    else:
        fetch = lambda after, limit: store().feedbacks.page(  # noqa: E731
            ctx.container.id, after, limit, to=ctx.actor.id)
    out = page_of(ctx, fetch, data, lambda f: f)
    return {**out, "items": shapes.feedbacks(out["items"])}


@dataclass
class PlanBox(Page):
    team: bool = False  # as a manager: plans you run for your team


@query("appraisals.plans.mine", permission=OWN, audiences=MEMBER)
def plans_mine(ctx: Context, data: PlanBox) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().plans.page(
        ctx.container.id, after, limit, **({"manager": ctx.actor.id} if data.team else {"person": ctx.actor.id})),
        data, lambda p: p)
    return {**out, "items": shapes.plans(out["items"])}


@command("appraisals.plans.start", permission=OWN, audiences=MEMBER)
def plans_start(ctx: Context, data: StartPlan) -> dict[str, Any]:
    """As a manager, start an improvement plan for one of your team."""
    with refusals():
        return shapes.plans([notes.start(ctx, data.person, given_of(data, ("person",)), as_staff=False)])[0]


@command("appraisals.plans.update", permission=OWN, audiences=MEMBER)
def plans_update(ctx: Context, data: ChangePlan) -> dict[str, Any]:
    with refusals():
        return shapes.plans([notes.change(ctx, data.id, given_of(data), as_staff=False)])[0]


@command("appraisals.plans.close", permission=OWN, audiences=MEMBER)
def plans_close(ctx: Context, data: ClosePlan) -> dict[str, Any]:
    with refusals():
        return shapes.plans([notes.close(ctx, data.id, data.status, data.outcome, as_staff=False)])[0]


@command("appraisals.plans.acknowledge", permission=OWN, audiences=MEMBER)
def plans_acknowledge(ctx: Context, data: One) -> dict[str, Any]:
    """Say you read the plan made for you."""
    with refusals():
        return shapes.plans([notes.acknowledge(ctx, data.id)])[0]


OPERATIONS = [mine_to_write, mine_about, review_open, review_save, review_acknowledge, mine_peers, team_reviews,
              feedback_give, feedback_mine, plans_mine, plans_start, plans_update, plans_close, plans_acknowledge]
