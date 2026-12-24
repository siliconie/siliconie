"""Giving (``member``): see campaigns here, give, and see what you gave."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, Page, command, page_of, query

from ..application import giving
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

MEMBER = ["member"]
GIVE = "fundraising.give"
PERMISSIONS = [GIVE]


@query("fundraising.place.list", permission=GIVE, audiences=MEMBER)
def place_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Campaigns here: live ones and those that closed, for members if you are one, and those open to everyone."""
    member = containers.is_member(ctx.actor.id, ctx.container.id)
    return page_of(ctx, lambda after, limit: store().campaigns.page(
        ctx.container.id, after, limit, statuses=[e.LIVE, e.CLOSED],
        visibilities=[] if member else [e.EVERYONE]), data, shapes.brief)


@dataclass
class One:
    id: UUID


@query("fundraising.place.show", permission=GIVE, audiences=MEMBER)
def place_show(ctx: Context, data: One) -> dict[str, Any]:
    """A campaign: its story, progress, milestones, updates, donor wall and your gifts."""
    with refusals():
        c = store().campaigns.get(data.id)
        if c is None or c.container_id != ctx.container.id or not giving.may_see(c, ctx.actor.id):
            raise Refused("no_such_campaign")
        return shapes.campaign(c, person=ctx.actor.id)


@dataclass
class Give:
    campaign: UUID
    amount: Decimal
    account: str  # the phone that pays, or for a card your email
    method: str = ""  # mobile_money (the default) or card
    network: str = ""
    public: bool = False  # name me on the donor wall
    name: str = ""  # the name to show, if not your own
    message: str = ""
    payer: dict[str, str] = field(default_factory=dict)
    return_url: str = ""


@command("fundraising.gift.give", permission=GIVE, audiences=MEMBER)
def gift_give(ctx: Context, data: Give) -> dict[str, Any]:
    """Give to a campaign. It counts once the payment is confirmed; for a card, ``next_url`` is the page to pay on.
    You stay off the donor wall unless you choose ``public``."""
    with refusals():
        g, next_url = giving.give(ctx, data.campaign, data.amount, person=ctx.actor.id, name=data.name,
                                  public=data.public, message=data.message,
                                  pay={"account": data.account, "method": data.method, "network": data.network,
                                       "payer": data.payer or None, "return_url": data.return_url})
    return {**shapes.gifts([g])[0], "next_url": next_url}


@query("fundraising.mine.list", permission=GIVE, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """What you gave here, newest first."""
    out = page_of(ctx, lambda after, limit: [g for g in store().gifts.of_person(ctx.container.id, ctx.actor.id)
                                             if after is None or str(g.id) < after][:limit], data, lambda g: g)
    return {**out, "items": shapes.gifts(out["items"])}


OPERATIONS = [place_list, place_show, gift_give, mine_list]
