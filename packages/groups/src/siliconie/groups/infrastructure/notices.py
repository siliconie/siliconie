"""Where notifications is installed: telling leaders of a request, and people when they're in or declined."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


def _tell(event: Any, people: list[Any], kind: str, title: str) -> None:
    if not people:
        return
    with system_context(event.container) as there:
        notifications.notify(there, people, kind, title, link=f"/groups/{event.group}", container=event.container)


@on("groups.member.requested")
def requested(ctx: Context, event: Any) -> None:
    _tell(event, list(event.leaders), "groups.requested",
          _("Someone asked to join %(group)s") % {"group": event.group_name})


@on("groups.member.joined")
def joined(ctx: Context, event: Any) -> None:
    _tell(event, [event.person], "groups.joined", _("You're in %(group)s") % {"group": event.group_name})


@on("groups.member.declined")
def declined(ctx: Context, event: Any) -> None:
    _tell(event, [event.person], "groups.declined",
          _("Your request to join %(group)s was declined") % {"group": event.group_name})


PLUGINS: list[Any] = []
LISTENERS = [requested, joined, declined]
