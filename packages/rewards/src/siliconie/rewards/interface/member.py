"""A person's own points in a place (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import points as app
from ..application.ports import now, refusals, store
from . import shapes

MEMBER = ["member"]
OWN = "rewards.mine"
PERMISSIONS = [OWN]


@query("rewards.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context) -> dict[str, Any]:
    """Your points here, and the rewards open now."""
    s, place, me = store(), ctx.container.id, ctx.actor.id
    kinds = [p for p in s.points.of(place) if p.active]
    return {"balances": [{**shapes.points(p), "balance": s.balances.of(p.id, me)} for p in kinds],
            "rewards": [shapes.offer(o) for o in s.offers.of(place) if o.open(now())]}


@query("rewards.mine.history", permission=OWN, audiences=MEMBER)
def mine_history(ctx: Context, data: Page) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().entries.page(ctx.container.id, ctx.actor.id, after, limit),
                   data, shapes.entry)


@query("rewards.mine.redemptions", permission=OWN, audiences=MEMBER)
def mine_redemptions(ctx: Context, data: Page) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: store().redemptions.page(
        ctx.container.id, ctx.actor.id, "", after, limit), data, shapes.redemption)


@dataclass
class One:
    id: UUID


@command("rewards.mine.redeem", permission=OWN, audiences=MEMBER)
def mine_redeem(ctx: Context, data: One) -> dict[str, Any]:
    """Spend points on a reward."""
    with refusals():
        return shapes.redemption(app.redeem(ctx, data.id))


@command("rewards.mine.cancel", permission=OWN, audiences=MEMBER)
def mine_cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Change your mind before it is handed over: the points come back."""
    with refusals():
        return shapes.redemption(app.cancel(ctx, data.id, own=True))


@dataclass
class Send:
    points: str
    to: UUID
    amount: int
    note: str = ""


@command("rewards.mine.send", permission=OWN, audiences=MEMBER)
def mine_send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send points to someone, where the place allows it."""
    with refusals():
        return shapes.entry(app.send(ctx, data.points, data.to, data.amount, data.note))


OPERATIONS = [mine_show, mine_history, mine_redemptions, mine_redeem, mine_cancel, mine_send]
