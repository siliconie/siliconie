"""Telling people the place replied to their rating. Types start with ``ratings.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("ratings.rating.replied")
def replied(ctx: Context, event: Any) -> None:
    r = store().ratings.get(event.rating)
    if r is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "ratings.reply", _("Your rating got a reply"), body=r.reply[:200],
                             container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [replied]
