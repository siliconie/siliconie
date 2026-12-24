"""Where notifications is installed: telling entrants their place when a league is settled, and when one is called
off."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("leagues.placed")
def placed(ctx: Context, event: Any) -> None:
    title = (_("You won %(prize)s in %(title)s (place %(place)s)") if event.prize
             else _("You finished in place %(place)s in %(title)s"))
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "leagues.placed",
                             title % {"prize": event.prize, "title": event.title, "place": event.place},
                             link=f"/leagues/{event.league}", container=event.container)


@on("leagues.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "leagues.cancelled",
                             _("%(title)s was called off") % {"title": event.title},
                             link=f"/leagues/{event.league}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [placed, cancelled]
