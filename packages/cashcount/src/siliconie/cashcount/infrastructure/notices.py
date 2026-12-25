"""Where notifications is installed: telling a counter their sheet was sent back."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("cashcount.sheet.returned")
def returned(ctx: Context, event: Any) -> None:
    if event.counter is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.counter], "cashcount.sheet.returned",
                             _("Count sheet %(number)s was sent back: %(reason)s") % {"number": event.number,
                                                                                    "reason": event.reason},
                             link=f"/cashcount/{event.sheet}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [returned]
