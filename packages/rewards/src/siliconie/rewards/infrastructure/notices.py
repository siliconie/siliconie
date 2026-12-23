"""Telling people about their points. Types start with ``rewards.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


@on("rewards.points.changed")
def changed(ctx: Context, event: Any) -> None:
    if event.kind not in (e.AWARDED, e.RECEIVED):
        return
    n = event.amount
    title = ngettext("You received %(n)d point", "You received %(n)d points", n) % {"n": n}
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], f"rewards.{event.kind}", title, link="/rewards",
                             container=event.container)


@on("rewards.redemption.given")
def given(ctx: Context, event: Any) -> None:
    r = store().redemptions.get(event.redemption)
    o = store().offers.get(r.offer_id) if r else None
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "rewards.given", _("Your reward was given"),
                             body=o.name if o else "", link="/rewards", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [changed, given]
