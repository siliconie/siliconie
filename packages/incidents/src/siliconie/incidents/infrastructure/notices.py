"""Telling people, where notifications is installed: who leads an investigation, who has an action, and that a
report is closed."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


def _tell(event: Any, who: Any, title: str, body: str = "") -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [who], "incidents.incident", title, body=body,
                             link=f"/incidents/{event.incident}", container=event.container)


@on("incidents.lead_given")
def lead_given(ctx: Context, event: Any) -> None:
    i = store().incidents.get(event.incident)
    if i is not None:
        _tell(event, event.lead, _("You lead the investigation of %(number)s") % {"number": i.number}, i.location)


@on("incidents.action_given")
def action_given(ctx: Context, event: Any) -> None:
    i = store().incidents.get(event.incident)
    if i is not None:
        _tell(event, event.owner, _("Action for you after %(number)s: %(title)s")
              % {"number": i.number, "title": event.title[:150]})


@on("incidents.closed")
def closed(ctx: Context, event: Any) -> None:
    i = store().incidents.get(event.incident)
    if i is not None and event.reporter is not None and event.reporter != i.closed_by:
        _tell(event, event.reporter, _("The incident you reported is closed: %(number)s") % {"number": i.number})


PLUGINS: list[Any] = []
LISTENERS = [lead_given, action_given, closed]
