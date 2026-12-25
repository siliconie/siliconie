"""Running a campaign: draft it, launch it, tell givers how it goes (updates, milestones spent), and close it at its
end date or by hand."""
from __future__ import annotations

from decimal import Decimal

from datetime import timedelta
from typing import Any

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import giving
from .events import Closed, Posted, Spent, Cancelled
from .ports import as_uuid, now, store

CLOSE_DUE = "fundraising.campaign.close_due"


def get(ctx: Context, campaign_id: Any, *, lock: bool = False) -> e.Campaign:
    key = as_uuid(campaign_id, "id")
    c = store().campaigns.locked(key) if lock else store().campaigns.get(key)
    if c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_campaign")
    return c


def _apply(c: e.Campaign, given: dict[str, Any]) -> None:
    if "title" in given:
        c.title = rules.text(given["title"], "title", 200, needed=True)
    if "story" in given:
        c.story = rules.text(given["story"], "story", 20000)
    if "goal" in given:
        if c.status != e.DRAFT and c.raised and rules.money(given["goal"], "goal") < c.raised:
            raise Rejected("goal", "below_raised")
        c.goal = rules.money(given["goal"], "goal")
    if given.get("currency"):
        cur = rules.currency(given["currency"])
        if cur != c.currency and c.status != e.DRAFT:
            raise Refused("currency_fixed")
        c.currency = cur
    if "ends_at" in given:
        c.ends_at = rules.when(given["ends_at"], "ends_at")
    if given.get("visibility") is not None:
        if given["visibility"] not in e.VISIBILITIES:
            raise Rejected("visibility", "invalid_campaign_visibility")
        c.visibility = given["visibility"]
    if "minimum" in given:
        c.minimum = rules.money(given["minimum"], "minimum")
    if "suggested" in given:
        amounts = [str(rules.money(a, "suggested")) for a in (given["suggested"] or [])]
        if len(amounts) > e.MOST_SUGGESTED:
            raise Rejected("suggested", "too_many_amounts")
        c.suggested = amounts
    if given.get("show_amounts") is not None:
        c.show_amounts = bool(given["show_amounts"])


def create(ctx: Context, given: dict[str, Any]) -> e.Campaign:
    c = e.Campaign(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=now())
    _apply(c, given)
    if not c.title:
        raise Rejected("title", "required")
    store().campaigns.add(c)
    for m in given.get("milestones") or []:
        add_milestone(ctx, c.id, m)
    ctx.changed("fundraising.campaign", resource=c.id)
    return c


def update(ctx: Context, campaign_id: Any, given: dict[str, Any]) -> e.Campaign:
    c = get(ctx, campaign_id, lock=True)
    if c.status in (e.CLOSED, e.CANCELLED):
        raise Refused(f"campaign_{c.status}")
    end = c.ends_at
    _apply(c, given)
    store().campaigns.save(c)
    if c.status == e.LIVE and c.ends_at != end:
        _schedule(c)
    ctx.changed("fundraising.campaign", resource=c.id)
    return c


def _schedule(c: e.Campaign) -> None:
    if c.ends_at is not None:
        jobs.schedule(CLOSE_DUE, {"id": str(c.id), "ends_at": c.ends_at.isoformat()}, container=c.container_id,
                      at=max(c.ends_at, now()), key=f"fundraising:close:{c.id}:{c.ends_at.isoformat()}")


def launch(ctx: Context, campaign_id: Any) -> e.Campaign:
    c = get(ctx, campaign_id, lock=True)
    if c.status != e.DRAFT:
        raise Refused("campaign_not_draft")
    rules.launchable(c)
    if c.ends_at is not None and c.ends_at <= now():
        raise Rejected("ends_at", "end_passed")
    c.status, c.launched_at = e.LIVE, now()
    store().campaigns.save(c)
    _schedule(c)
    ctx.changed("fundraising.campaign", resource=c.id)
    return c


def close(ctx: Context, campaign_id: Any, *, by_hand: bool = True) -> e.Campaign:
    c = get(ctx, campaign_id, lock=True) if by_hand else store().campaigns.locked(campaign_id)
    if c is None or c.status != e.LIVE:
        raise Refused("campaign_not_open")
    c.status, c.closed_at = e.CLOSED, now()
    store().campaigns.save(c)
    ctx.emit(Closed(campaign=c.id, container=c.container_id))
    ctx.changed("fundraising.campaign", resource=c.id)
    return c


def close_due(ctx: Context, campaign_id: Any, ends_at: str) -> str:
    c = store().campaigns.get(as_uuid(campaign_id, "id"))
    if c is None or c.status != e.LIVE or c.ends_at is None or c.ends_at.isoformat() != ends_at:
        return "skipped"
    if c.ends_at > now() + timedelta(seconds=5):
        return "skipped"
    close(ctx, c.id, by_hand=False)
    return "closed"


def _gifts(campaign_id: UUID, statuses: list[str]) -> list[e.Gift]:
    out: list[e.Gift] = []
    after = None
    while True:
        found = store().gifts.page(campaign_id, after, 500, statuses=statuses)
        out.extend(found)
        if len(found) < 500:
            return out
        after = str(found[-1].id)


def cancel(ctx: Context, campaign_id: Any, reason: Any, *, refund: bool = False) -> tuple[e.Campaign, dict[str, Any]]:
    """Call off a draft or a live campaign. Once money came in, it is called off only with ``refund``: gifts paid
    online go back through the checkout now, gifts still coming in go back when they arrive, and gifts recorded by
    hand are listed for staff to give back the way they came (then marked with ``fundraising.gift.refund``)."""
    c = get(ctx, campaign_id, lock=True)
    if c.status not in (e.DRAFT, e.LIVE):
        raise Refused(f"campaign_{c.status}")
    pending = store().gifts.page(c.id, None, 1, statuses=[e.PENDING])
    if (c.givers or pending) and not refund:
        raise Refused("campaign_has_gifts")
    c.reason = rules.text(reason, "reason", 500, needed=True)
    c.status, c.closed_at = e.CANCELLED, now()
    store().campaigns.save(c)
    report: dict[str, Any] = {"refunded": 0, "refunded_amount": "0.00", "by_hand": [], "not_refunded": []}
    total = Decimal("0.00")
    givers: list[UUID] = []
    for g in _gifts(c.id, [e.RECEIVED]):
        if g.person_id is not None:
            givers.append(g.person_id)
        if g.way != e.ONLINE:
            report["by_hand"].append({"gift": g.id, "name": g.name, "amount": str(g.amount), "way": g.way,
                                      "reference": g.reference})
            continue
        if giving.give_back(ctx, g.id):
            report["refunded"] += 1
            total += g.amount
        else:
            report["not_refunded"].append({"gift": g.id, "name": g.name, "amount": str(g.amount)})
    report["refunded_amount"] = str(total.quantize(Decimal("0.01")))
    report["still_coming"] = len(_gifts(c.id, [e.PENDING]))
    giving.recount(ctx, c.id)
    if givers:
        ctx.emit(Cancelled(campaign=c.id, container=c.container_id, givers=list(dict.fromkeys(givers))))
    ctx.changed("fundraising.campaign", resource=c.id)
    return store().campaigns.get(c.id), report


def post(ctx: Context, campaign_id: Any, title: Any, body: Any) -> e.Update:
    c = get(ctx, campaign_id)
    if c.status == e.DRAFT or c.status == e.CANCELLED:
        raise Refused("campaign_not_launched")
    u = e.Update(id=new_id(), campaign_id=c.id, title=rules.text(title, "title", 200, needed=True),
                 body=rules.text(body, "body", 10000, needed=True), by=ctx.actor.id, at=now())
    store().updates.add(u)
    ctx.emit(Posted(update=u.id, campaign=c.id, container=c.container_id))
    ctx.changed("fundraising.campaign", resource=c.id)
    return u


# -- milestones -----------------------------------------------------------------------------------------------------
def add_milestone(ctx: Context, campaign_id: Any, given: dict[str, Any]) -> e.Milestone:
    c = get(ctx, campaign_id)
    have = store().milestones.of(c.id)
    if len(have) >= e.MOST_MILESTONES:
        raise Rejected("milestones", "too_many_milestones")
    m = e.Milestone(id=new_id(), campaign_id=c.id, title=rules.text(given.get("title"), "title", 200, needed=True),
                    amount=rules.money(given.get("amount"), "amount"), position=len(have))
    store().milestones.add(m)
    ctx.changed("fundraising.campaign", resource=c.id)
    return m


def milestone_of(ctx: Context, milestone_id: Any) -> tuple[e.Campaign, e.Milestone]:
    m = store().milestones.get(as_uuid(milestone_id, "id"))
    c = store().campaigns.get(m.campaign_id) if m else None
    if m is None or c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_milestone")
    return c, m


def spend(ctx: Context, milestone_id: Any, note: Any) -> e.Milestone:
    """Say a milestone's money was spent, and on what: givers are told."""
    c, m = milestone_of(ctx, milestone_id)
    if m.status == e.SPENT:
        raise Refused("milestone_spent")
    m.status, m.note, m.spent_at, m.spent_by = e.SPENT, rules.text(note, "note", 2000, needed=True), now(), \
        ctx.actor.id
    store().milestones.save(m)
    ctx.emit(Spent(milestone=m.id, campaign=c.id, container=c.container_id))
    ctx.changed("fundraising.campaign", resource=c.id)
    return m


def remove_milestone(ctx: Context, milestone_id: Any) -> None:
    c, m = milestone_of(ctx, milestone_id)
    if m.status == e.SPENT:
        raise Refused("milestone_spent")
    store().milestones.remove(m.id)
    ctx.changed("fundraising.campaign", resource=c.id)
