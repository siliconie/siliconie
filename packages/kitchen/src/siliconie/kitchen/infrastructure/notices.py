"""Where notifications is installed: telling whoever took an order that it's ready."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("kitchen.order.ready")
def ready(ctx: Context, event: Any) -> None:
    if event.taken_by is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.taken_by], "kitchen.order.ready",
                             _("Order %(number)s is ready %(label)s") % {"number": event.number,
                                                                         "label": event.label},
                             link=f"/kitchen/{event.order}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [ready]
