"""A place's points and rewards, for the people who run it (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import points as app
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, WRITE, AWARD = "rewards.read", "rewards.manage", "rewards.award"
PERMISSIONS = [READ, WRITE, AWARD]


def given_of(data: Any) -> dict[str, Any]:
    return {k: v for k, v in vars(data).items() if k != "id" and v is not None}


@query("rewards.points.list", permission=READ, audiences=MANAGE)
def points_list(ctx: Context) -> dict[str, Any]:
    return {"items": [shapes.points(p) for p in store().points.of(ctx.container.id)]}


@dataclass
class Kind:
    code: str  # short, lower-case: "stars"
    name: str
    transferable: bool = False
    most: int | None = None


@command("rewards.points.create", permission=WRITE, audiences=MANAGE)
def points_create(ctx: Context, data: Kind) -> dict[str, Any]:
    with refusals():
        return shapes.points(app.create_kind(ctx, vars(data)))


@dataclass
class KindChange:
    id: str  # its id or code
    name: str | None = None
    transferable: bool | None = None
    most: int | None = None
    active: bool | None = None


@command("rewards.points.update", permission=WRITE, audiences=MANAGE)
def points_update(ctx: Context, data: KindChange) -> dict[str, Any]:
    with refusals():
        return shapes.points(app.change_kind(ctx, data.id, given_of(data)))


@dataclass
class Balances(Page):
    points: str = ""


@query("rewards.balance.list", permission=READ, audiences=MANAGE)
def balance_list(ctx: Context, data: Balances) -> dict[str, Any]:
    """Who holds this kind of points, and how many."""
    with refusals():
        p = app.kind(ctx.container.id, data.points)
    return page_of(ctx, lambda after, limit: [
        type("Row", (), {"id": i, "person": who, "balance": n})() for i, who, n in
        store().balances.page(p.id, after, limit)], data, lambda r: {"person": str(r.person), "balance": r.balance})


@dataclass
class History(Page):
    person: UUID | None = None


@query("rewards.entry.list", permission=READ, audiences=MANAGE)
def entry_list(ctx: Context, data: History) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().entries.page(ctx.container.id, data.person, after, limit),
                   data, shapes.entry)


@dataclass
class Award:
    person: UUID
    points: str
    amount: int
    reason: str = ""


@command("rewards.award", permission=AWARD, audiences=MANAGE)
def award(ctx: Context, data: Award) -> dict[str, Any]:
    with refusals():
        return shapes.entry(app.award(ctx, ctx.container.id, data.person, data.points, data.amount, data.reason))


@command("rewards.take", permission=AWARD, audiences=MANAGE)
def take(ctx: Context, data: Award) -> dict[str, Any]:
    """Take points back, with a reason."""
    with refusals():
        return shapes.entry(app.take(ctx, ctx.container.id, data.person, data.points, data.amount, data.reason))


@query("rewards.reward.list", permission=READ, audiences=MANAGE)
def reward_list(ctx: Context) -> dict[str, Any]:
    return {"items": [shapes.offer(o) for o in store().offers.of(ctx.container.id)]}


@dataclass
class Reward:
    points: str
    name: str
    price: int
    description: str = ""
    stock: int | None = None
    per_person: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


@command("rewards.reward.create", permission=WRITE, audiences=MANAGE)
def reward_create(ctx: Context, data: Reward) -> dict[str, Any]:
    with refusals():
        return shapes.offer(app.create_offer(ctx, vars(data)))


@dataclass
class RewardChange:
    id: UUID
    name: str | None = None
    price: int | None = None
    description: str | None = None
    stock: int | None = None
    per_person: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    active: bool | None = None


@command("rewards.reward.update", permission=WRITE, audiences=MANAGE)
def reward_update(ctx: Context, data: RewardChange) -> dict[str, Any]:
    with refusals():
        return shapes.offer(app.change_offer(ctx, data.id, given_of(data)))


@dataclass
class Redemptions(Page):
    status: str = ""
    person: UUID | None = None


@query("rewards.redemption.list", permission=READ, audiences=MANAGE)
def redemption_list(ctx: Context, data: Redemptions) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().redemptions.page(
        ctx.container.id, data.person, data.status, after, limit), data, shapes.redemption)


@dataclass
class One:
    id: UUID


@command("rewards.redemption.give", permission=AWARD, audiences=MANAGE)
def redemption_give(ctx: Context, data: One) -> dict[str, Any]:
    """Mark a reward as handed over."""
    with refusals():
        return shapes.redemption(app.give(ctx, data.id))


@command("rewards.redemption.cancel", permission=AWARD, audiences=MANAGE)
def redemption_cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Cancel a reward not handed over: the points go back."""
    with refusals():
        return shapes.redemption(app.cancel(ctx, data.id))


OPERATIONS = [points_list, points_create, points_update, balance_list, entry_list, award, take, reward_list,
              reward_create, reward_update, redemption_list, redemption_give, redemption_cancel]
