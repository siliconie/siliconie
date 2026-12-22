"""Telling people, where notifications is installed: the person when their pay changes or a benefit starts, and the
proposer when a proposal is declined. Amounts are not sent: notices may be read where pay should not be."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


def _tell(place: Any, person: Any, title: str, link: str) -> None:
    if person is not None:
        with system_context(place) as there:
            notifications.notify(there, [person], "compensation.update", title, link=link, container=place)


@on("compensation.decided")
def decided(ctx: Context, event: Any) -> None:
    if event.status == "applied":
        _tell(event.container, event.person, _("Your pay was updated"), "/compensation/mine")
    else:
        _tell(event.container, event.proposed_by, _("A pay proposal you made was declined"),
              f"/compensation/changes/{event.change}")


@on("compensation.benefit.started")
def started(ctx: Context, event: Any) -> None:
    _tell(event.container, event.person, _("You were enrolled in a benefit plan"), "/compensation/mine")


PLUGINS: list[Any] = []
LISTENERS = [decided, started]
