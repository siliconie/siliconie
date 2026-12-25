"""Giving: online through the checkout (payments), or recorded by staff for cash, bank transfers and the like. A
gift counts toward the total once received. Givers choose whether to be named on the donor wall."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import GoalReached, Received
from .ports import as_uuid, checkout, now, store


def may_see(c: e.Campaign, person: UUID | None) -> bool:
    if c.status in (e.DRAFT, e.CANCELLED):
        return False
    return c.visibility == e.EVERYONE or (person is not None and containers.is_member(person, c.container_id))


def get(ctx: Context, gift_id: Any) -> e.Gift:
    g = store().gifts.get(as_uuid(gift_id, "id"))
    if g is None or g.container_id != ctx.container.id:
        raise Refused("no_such_gift")
    return g


def give(ctx: Context, campaign_id: Any, amount: Any, *, person: UUID, name: Any = "", public: bool = False,
         message: Any = "", pay: dict[str, Any]) -> tuple[e.Gift, str]:
    c = store().campaigns.get(as_uuid(campaign_id, "campaign"))
    if c is None or c.container_id != ctx.container.id or not may_see(c, person):
        raise Refused("no_such_campaign")
    total = rules.money(amount)
    rules.giveable(c, total, now())
    how = checkout()
    if how is None:
        raise Refused("online_gifts_unavailable")
    g = e.Gift(id=new_id(), container_id=c.container_id, campaign_id=c.id, amount=total, currency=c.currency,
               person_id=person, name=rules.text(name, "name", 100), public=bool(public),
               message=rules.text(message, "message", 500), created_at=now())
    store().gifts.add(g)
    started = how.start(ctx, total, c.currency, rules.text(pay.get("account"), "account", 100, needed=True),
                        reference=str(g.id), description=c.title[:100], method=str(pay.get("method") or ""),
                        network=str(pay.get("network") or ""), person=person, payer=pay.get("payer"),
                        return_url=str(pay.get("return_url") or ""))
    g.payment_id = as_uuid(started.get("id"), "payment")
    store().gifts.save(g)
    if started.get("status") == "succeeded":
        received(ctx, g.id)
    elif started.get("status") == "failed":
        failed(ctx, g.id)
    return store().gifts.get(g.id), str(started.get("next_url") or "")


def record(ctx: Context, campaign_id: Any, amount: Any, *, way: Any, name: Any = "", person: Any = None,
           public: bool = False, message: Any = "", reference: Any = "") -> e.Gift:
    """A gift that came another way (cash at a service, a bank transfer): received at once."""
    from .campaigns import get as campaign

    c = campaign(ctx, campaign_id)
    if c.status not in (e.LIVE, e.CLOSED):
        raise Refused("campaign_not_launched")
    if way not in (e.CASH, e.BANK, e.OTHER):
        raise Rejected("way", "invalid_way")
    total = rules.money(amount)
    if total <= 0:
        raise Rejected("amount", "out_of_range")
    who = as_uuid(person, "person")
    g = e.Gift(id=new_id(), container_id=c.container_id, campaign_id=c.id, amount=total, currency=c.currency,
               person_id=who, name=rules.text(name, "name", 100), public=bool(public),
               message=rules.text(message, "message", 500), way=way, reference=rules.text(reference, "reference", 100),
               recorded_by=ctx.actor.id, created_at=now())
    if who is None and not g.name:
        raise Rejected("name", "say_who_gave")
    store().gifts.add(g)
    received(ctx, g.id)
    return store().gifts.get(g.id)


def _recount(ctx: Context, campaign_id: UUID) -> None:
    c = store().campaigns.locked(campaign_id)
    raised, givers = store().gifts.totals(c.id)
    c.raised, c.givers = raised, givers
    reached = c.goal > 0 and c.raised >= c.goal and c.goal_reached_at is None
    if reached:
        c.goal_reached_at = now()
    store().campaigns.save(c)
    if reached:
        ctx.emit(GoalReached(campaign=c.id, container=c.container_id))
    ctx.changed("fundraising.campaign", resource=c.id)


def received(ctx: Context, gift_id: UUID) -> None:
    g = store().gifts.locked(gift_id)
    if g is None or g.status != e.PENDING:
        return
    g.status, g.received_at = e.RECEIVED, now()
    store().gifts.save(g)
    c = store().campaigns.get(g.campaign_id)
    if c is not None and c.status == e.CANCELLED:  # it arrived after the campaign was called off: give it back
        give_back(ctx, g.id)
        _recount(ctx, g.campaign_id)
        return
    _recount(ctx, g.campaign_id)
    ctx.emit(Received(gift=g.id, campaign=g.campaign_id, container=g.container_id, person=g.person_id))


def recount(ctx: Context, campaign_id: UUID) -> None:
    _recount(ctx, campaign_id)


def give_back(ctx: Context, gift_id: UUID) -> bool:
    """Refund an online gift through the checkout, for a campaign called off. False when it can't be."""
    g = store().gifts.locked(gift_id)
    if g is None or g.status != e.RECEIVED or g.way != e.ONLINE or g.payment_id is None:
        return False
    how = checkout()
    try:
        done = bool(how and how.refund(ctx, g.payment_id))
    except Exception:  # noqa: BLE001 - a provider that can't refund leaves the gift for staff
        done = False
    if done:
        g.status = e.REFUNDED
        store().gifts.save(g)
    return done


def failed(ctx: Context, gift_id: UUID) -> None:
    g = store().gifts.locked(gift_id)
    if g is not None and g.status == e.PENDING:
        g.status = e.FAILED
        store().gifts.save(g)


def refund(ctx: Context, gift_id: Any) -> e.Gift:
    """Give a gift back: online through the checkout; one recorded by hand is marked refunded once it was paid
    back the same way."""
    g = get(ctx, gift_id)
    g = store().gifts.locked(g.id)
    if g.status != e.RECEIVED:
        raise Refused("gift_not_received")
    if g.way == e.ONLINE:
        how = checkout()
        if how is None or g.payment_id is None or not how.refund(ctx, g.payment_id):
            raise Refused("refund_failed")
    g.status = e.REFUNDED
    store().gifts.save(g)
    _recount(ctx, g.campaign_id)
    return g
