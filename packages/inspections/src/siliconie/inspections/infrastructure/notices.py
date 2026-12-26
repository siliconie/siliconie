"""Telling people, where notifications is installed: an action given to them, and an action done."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("inspections.action_assigned")
def assigned(ctx: Context, event: Any) -> None:
    a = store().actions.get(event.action)
    if a is None:
        return
    due = _(" by %(day)s") % {"day": a.due_on} if a.due_on else ""
    with system_context(event.container) as there:
        notifications.notify(there, [event.owner], "inspections.action",
                             _("Action for you%(due)s: %(title)s") % {"due": due, "title": a.title[:150]},
                             body=a.done_note, link=f"/inspections/actions/{a.id}", container=event.container)


@on("inspections.action_done")
def done(ctx: Context, event: Any) -> None:
    a = store().actions.get(event.action)
    x = store().inspections.get(a.inspection_id) if a else None
    if x is None or x.inspector_id is None or x.inspector_id == a.done_by:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [x.inspector_id], "inspections.action",
                             _("Action done, to verify: %(title)s") % {"title": a.title[:150]},
                             body=a.done_note, link=f"/inspections/actions/{a.id}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [assigned, done]
