"""Telling people, where notifications is installed: those who may vote when a ballot opens and the day before it
closes if they have not voted yet, and everyone who could vote when it closes or is called off."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


def _tell(place: Any, people: list[Any], title: str, link: str, body: str = "") -> None:
    if not people:
        return
    with system_context(place) as there:
        notifications.notify(there, people, "ballots.ballot", title, body=body, link=link, container=place)


def _everyone(ballot: Any) -> list[Any]:
    out, after = [], None
    while True:
        page = store().electors.page(ballot, after, 1000)
        out.extend(x.person_id for x in page)
        if len(page) < 1000:
            return out
        after = str(page[-1].id)


@on("ballots.opened")
def opened(ctx: Context, event: Any) -> None:
    b = store().ballots.get(event.ballot)
    if b is not None:
        _tell(b.container_id, _everyone(b.id), _("You can vote: %(title)s") % {"title": b.title},
              f"/ballots/{b.id}")


@on("ballots.closed")
def closed(ctx: Context, event: Any) -> None:
    b = store().ballots.get(event.ballot)
    if b is not None:
        _tell(b.container_id, _everyone(b.id), _("Voting closed: %(title)s") % {"title": b.title},
              f"/ballots/{b.id}",
              "" if event.quorum_met else _("Too few voted for the result to stand."))


@on("ballots.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    b = store().ballots.get(event.ballot)
    if b is not None:
        _tell(b.container_id, _everyone(b.id), _("Voting was called off: %(title)s") % {"title": b.title},
              f"/ballots/{b.id}", b.reason)


@on("ballots.closing")
def closing(ctx: Context, event: Any) -> None:
    b = store().ballots.get(event.ballot)
    if b is not None:
        _tell(b.container_id, list(event.waiting), _("Voting closes soon: %(title)s") % {"title": b.title},
              f"/ballots/{b.id}")


PLUGINS: list[Any] = []
LISTENERS = [opened, closed, cancelled, closing]
