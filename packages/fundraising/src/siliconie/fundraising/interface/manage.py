"""Running fundraising in a place (``manage``): campaigns, their updates and milestones, and every gift."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import campaigns, giving
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "fundraising.read", "fundraising.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Listing(Page):
    status: str = ""


@query("fundraising.campaign.list", permission=READ, audiences=MANAGE)
def campaign_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's campaigns, newest first, with what each has raised."""
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_campaign_status")
    return page_of(ctx, lambda after, limit: store().campaigns.page(
        ctx.container.id, after, limit, statuses=[data.status] if data.status else []), data, shapes.brief)


@dataclass
class One:
    id: UUID


@query("fundraising.campaign.show", permission=READ, audiences=MANAGE)
def campaign_show(ctx: Context, data: One) -> dict[str, Any]:
    """A campaign with its milestones, updates and donor wall."""
    with refusals():
        return shapes.campaign(campaigns.get(ctx, data.id), staff=True)


@dataclass
class Create:
    title: str
    story: str = ""
    goal: Decimal = Decimal("0")
    currency: str = "TZS"
    ends_at: datetime | None = None
    visibility: str = e.PLACE
    minimum: Decimal = Decimal("0")
    suggested: list[Decimal] = field(default_factory=list)
    show_amounts: bool = False
    milestones: list[dict[str, Any]] = field(default_factory=list)  # [{"title": "...", "amount": "..."}]


@command("fundraising.campaign.create", permission=WRITE, audiences=MANAGE)
def campaign_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Draft a campaign. It takes gifts once launched."""
    with refusals():
        return shapes.campaign(campaigns.create(ctx, vars(data)), staff=True)


@dataclass
class Update:
    id: UUID
    title: str | None = None
    story: str | None = None
    goal: Decimal | None = None
    currency: str | None = None
    ends_at: datetime | None = None
    visibility: str | None = None
    minimum: Decimal | None = None
    suggested: list[Decimal] | None = None
    show_amounts: bool | None = None


@command("fundraising.campaign.update", permission=WRITE, audiences=MANAGE)
def campaign_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change a campaign. Its currency is fixed once launched, and its goal can't drop below what was raised."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        return shapes.campaign(campaigns.update(ctx, data.id, given), staff=True)


@command("fundraising.campaign.launch", permission=WRITE, audiences=MANAGE)
def campaign_launch(ctx: Context, data: One) -> dict[str, Any]:
    """Start taking gifts. It closes on its own at its end date, if it has one."""
    with refusals():
        return shapes.campaign(campaigns.launch(ctx, data.id), staff=True)


@command("fundraising.campaign.close", permission=WRITE, audiences=MANAGE)
def campaign_close(ctx: Context, data: One) -> dict[str, Any]:
    """Stop taking gifts now. Givers are told what was raised."""
    with refusals():
        return shapes.campaign(campaigns.close(ctx, data.id), staff=True)


@dataclass
class Cancel:
    id: UUID
    reason: str
    refund: bool = False  # needed once anyone has given: their gifts are given back


@command("fundraising.campaign.cancel", permission=WRITE, audiences=MANAGE)
def campaign_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Call off a campaign. Once anyone has given, say ``refund``: online gifts go back now, gifts still coming in
    go back when they arrive, and gifts recorded by hand are listed to give back the way they came."""
    with refusals():
        c, report = campaigns.cancel(ctx, data.id, data.reason, refund=data.refund)
        return {**shapes.campaign(c, staff=True), "refunds": report}


@dataclass
class Post:
    campaign: UUID
    title: str
    body: str


@command("fundraising.update.post", permission=WRITE, audiences=MANAGE)
def update_post(ctx: Context, data: Post) -> dict[str, Any]:
    """Tell givers how it's going: shown on the campaign and sent to everyone who gave."""
    with refusals():
        u = campaigns.post(ctx, data.campaign, data.title, data.body)
    return {"id": u.id, "title": u.title, "body": u.body, "at": u.at}


@dataclass
class AddMilestone:
    campaign: UUID
    title: str
    amount: Decimal


@command("fundraising.milestone.add", permission=WRITE, audiences=MANAGE)
def milestone_add(ctx: Context, data: AddMilestone) -> dict[str, Any]:
    """Say what part of the money goes to (a roof, 40 desks)."""
    with refusals():
        m = campaigns.add_milestone(ctx, data.campaign, {"title": data.title, "amount": data.amount})
    return {"id": m.id, "title": m.title, "amount": m.amount, "status": m.status}


@dataclass
class Spend:
    id: UUID
    note: str


@command("fundraising.milestone.spend", permission=WRITE, audiences=MANAGE)
def milestone_spend(ctx: Context, data: Spend) -> dict[str, Any]:
    """Say a milestone's money was spent, and on what. Givers are told."""
    with refusals():
        m = campaigns.spend(ctx, data.id, data.note)
    return {"id": m.id, "title": m.title, "amount": m.amount, "status": m.status, "note": m.note}


@command("fundraising.milestone.remove", permission=WRITE, audiences=MANAGE)
def milestone_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Remove a milestone not yet spent."""
    with refusals():
        campaigns.remove_milestone(ctx, data.id)
    return {"removed": True}


@dataclass
class Gifts(Page):
    campaign: UUID | None = None
    status: str = ""


@query("fundraising.gift.list", permission=READ, audiences=MANAGE)
def gift_list(ctx: Context, data: Gifts) -> dict[str, Any]:
    """Every gift to a campaign, newest first, with names even where the giver stays off the wall."""
    with refusals():
        c = campaigns.get(ctx, data.campaign)
        if data.status and data.status not in e.GIFT_STATUSES:
            raise Rejected("status", "invalid_gift_status")
    out = page_of(ctx, lambda after, limit: store().gifts.page(
        c.id, after, limit, statuses=[data.status] if data.status else []), data, lambda g: g)
    return {**out, "items": shapes.gifts(out["items"])}


@dataclass
class Record:
    campaign: UUID
    amount: Decimal
    way: str  # cash, bank or other
    name: str = ""
    person: UUID | None = None
    public: bool = False  # only with the giver's agreement
    message: str = ""
    reference: str = ""  # a receipt or bank reference


@command("fundraising.gift.record", permission=WRITE, audiences=MANAGE)
def gift_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Record a gift that came another way: cash at a service, a bank transfer."""
    with refusals():
        g = giving.record(ctx, data.campaign, data.amount, way=data.way, name=data.name, person=data.person,
                          public=data.public, message=data.message, reference=data.reference)
    return shapes.gifts([g])[0]


@command("fundraising.gift.refund", permission=WRITE, audiences=MANAGE)
def gift_refund(ctx: Context, data: One) -> dict[str, Any]:
    """Give a gift back. An online gift is refunded through payments; one recorded by hand is marked refunded once
    paid back the same way."""
    with refusals():
        return shapes.gifts([giving.refund(ctx, data.id)])[0]


OPERATIONS = [campaign_list, campaign_show, campaign_create, campaign_update, campaign_launch, campaign_close,
              campaign_cancel, update_post, milestone_add, milestone_spend, milestone_remove, gift_list, gift_record,
              gift_refund]
