"""Telling people, where notifications is installed: givers when their gift arrives and as the campaign goes on
(updates, milestones spent, closing); the place's staff when the goal is reached."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


def _tell(place: Any, people: list[Any], title: str, link: str, body: str = "") -> None:
    people = [p for p in dict.fromkeys(people) if p is not None]
    if people:
        with system_context(place) as there:
            notifications.notify(there, people, "fundraising.campaign", title, body=body, link=link, container=place)


@on("fundraising.gift.received")
def received(ctx: Context, event: Any) -> None:
    c = store().campaigns.get(event.campaign)
    g = store().gifts.get(event.gift)
    if c is not None and g is not None and event.person is not None:
        _tell(c.container_id, [event.person], _("Thank you for giving to %(title)s") % {"title": c.title},
              f"/fundraising/{c.id}", _("We received %(amount)s %(currency)s.") % {"amount": g.amount,
                                                                                   "currency": g.currency})


@on("fundraising.update.posted")
def posted(ctx: Context, event: Any) -> None:
    c = store().campaigns.get(event.campaign)
    u = next((x for x in store().updates.of(event.campaign, 5) if x.id == event.update), None)
    if c is not None and u is not None:
        _tell(c.container_id, store().gifts.givers(c.id), _("News from %(title)s: %(update)s") % {
            "title": c.title, "update": u.title}, f"/fundraising/{c.id}")


@on("fundraising.milestone.spent")
def spent(ctx: Context, event: Any) -> None:
    c = store().campaigns.get(event.campaign)
    m = store().milestones.get(event.milestone)
    if c is not None and m is not None:
        _tell(c.container_id, store().gifts.givers(c.id), _("Your gift at work: %(title)s") % {"title": m.title},
              f"/fundraising/{c.id}", m.note)


@on("fundraising.closed")
def closed(ctx: Context, event: Any) -> None:
    c = store().campaigns.get(event.campaign)
    if c is not None:
        _tell(c.container_id, store().gifts.givers(c.id), _("%(title)s has closed") % {"title": c.title},
              f"/fundraising/{c.id}", _("Together you gave %(amount)s %(currency)s.") % {"amount": c.raised,
                                                                                        "currency": c.currency})


@on("fundraising.goal.reached")
def reached(ctx: Context, event: Any) -> None:
    c = store().campaigns.get(event.campaign)
    if c is not None and c.created_by is not None:
        _tell(c.container_id, [c.created_by], _("Goal reached: %(title)s") % {"title": c.title},
              f"/fundraising/{c.id}")



@on("fundraising.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    c = store().campaigns.get(event.campaign)
    if c is not None:
        _tell(c.container_id, list(event.givers), _("%(title)s was called off") % {"title": c.title},
              f"/fundraising/{c.id}", _("Your gift is being given back. %(reason)s") % {"reason": c.reason})


PLUGINS: list[Any] = []
LISTENERS = [received, posted, spent, closed, reached, cancelled]
