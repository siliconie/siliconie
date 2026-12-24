"""Telling a person, where notifications is installed, of a badge earned or a new level."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("achievements.earned")
def earned(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "achievements.earned",
                             _("You earned the %(name)s badge") % {"name": event.name}, link="/achievements",
                             container=event.container)


@on("achievements.levelled")
def levelled(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "achievements.levelled",
                             _("You reached level %(level)s") % {"level": event.level}, link="/achievements",
                             container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [earned, levelled]
