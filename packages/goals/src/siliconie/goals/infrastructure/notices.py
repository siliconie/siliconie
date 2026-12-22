"""Telling people, where notifications is installed: a manager that a goal was proposed, and the person when a goal
is set or agreed for them, or sent back."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


def _tell(place: Any, person: Any, title: str, link: str, body: str = "") -> None:
    with system_context(place) as there:
        notifications.notify(there, [person], "goals.goal", title, body=body, link=link, container=place)


@on("goals.proposed")
def proposed(ctx: Context, event: Any) -> None:
    g = store().goals.get(event.goal)
    if g is None or event.approver is None:
        return
    who = identity.actors([event.person]).get(event.person)
    _tell(event.container, event.approver, _("%(name)s proposed a goal: %(title)s") % {
        "name": who.display_name if who else "", "title": g.title}, f"/goals/team/{g.id}")


@on("goals.changed")
def changed(ctx: Context, event: Any) -> None:
    g = store().goals.get(event.goal)
    if g is None or event.person is None or event.by == event.person or event.status != "active":
        return
    _tell(event.container, event.person, _("A goal was agreed for you: %(title)s") % {"title": g.title},
          f"/goals/mine/{g.id}")


@on("goals.returned")
def returned(ctx: Context, event: Any) -> None:
    g = store().goals.get(event.goal)
    if g is not None:
        _tell(event.container, event.person, _("Your goal was sent back: %(title)s") % {"title": g.title},
              f"/goals/mine/{g.id}", event.note)


PLUGINS: list[Any] = []
LISTENERS = [proposed, changed, returned]
