"""Reminding an activity's owner, where notifications is installed. Types start with ``activities.``, so people can
mute them."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store, subject_of
from ..domain.errors import Rejected


@on("activities.activity.due")
def due(ctx: Context, event: Any) -> None:
    a = store().activities.get(event.activity)
    if a is None or a.owner_id is None:
        return
    with system_context(a.container_id) as there:
        link, about = "", ""
        if a.subject_type:
            try:
                subject = subject_of(a.subject_type)
                link, about = subject.link(there, a.subject_id), subject.title(there, a.subject_id)
            except Rejected:
                pass
        body = _("About %(about)s.") % {"about": about} if about else ""
        notifications.notify(there, [a.owner_id], f"activities.{a.kind}", a.title, body=body, link=link,
                             container=a.container_id)


PLUGINS: list[Any] = []
LISTENERS = [due]
