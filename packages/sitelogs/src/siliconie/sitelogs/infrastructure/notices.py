"""Telling whoever signed a log, where notifications is installed, when it is sent back."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("sitelogs.returned")
def returned(ctx: Context, event: Any) -> None:
    log = store().logs.get(event.log)
    s = store().sites.get(event.site)
    if log is None or s is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.to], "sitelogs.log",
                             _("Site log sent back: %(site)s, %(day)s") % {"site": s.name, "day": log.day},
                             body=log.returned, link=f"/sitelogs/{log.id}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [returned]
