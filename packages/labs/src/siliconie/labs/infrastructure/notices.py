"""Telling the clinician who ordered tests, where notifications is installed, when results are released; at once
and marked critical when any result is beyond its critical range."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("labs.released")
def released(ctx: Context, event: Any) -> None:
    o = store().orders.get(event.order)
    if o is None:
        return
    title = (_("CRITICAL lab result: %(number)s") if event.critical else _("Lab results ready: %(number)s")) % {
        "number": o.number}
    with system_context(event.container) as there:
        notifications.notify(there, [event.ordered_by], "labs.result", title, link=f"/labs/{o.id}",
                             container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [released]
