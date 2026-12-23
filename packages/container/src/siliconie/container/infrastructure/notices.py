"""Telling people about their places, through notifications (when installed): being removed from one, an answer
to their request to join, and what became of their request to have a place built."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain.entities import APPROVE, REJECT, RETURN

IMPORTANT = ("push", "email")


def _name(container: Any) -> str:
    c = store().containers.get(container) if container else None
    return c.name if c is not None else _("a place")


@on("container.member.removed")
def removed(ctx: Context, event: Any) -> None:
    notifications.notify(ctx, [event.member], "container.removed",
                         _("You were removed from %(place)s") % {"place": _name(event.container)},
                         container=event.container, channels=IMPORTANT)


@on("container.join_request.decided")
def decided(ctx: Context, event: Any) -> None:
    title = {"approved": _("You can now use %(place)s: your request to join was accepted"),
             "rejected": _("Your request to join %(place)s was declined")}.get(event.status)
    if title:
        notifications.notify(ctx, [event.person], f"container.join_{event.status}",
                             title % {"place": _name(event.container)}, container=event.container, channels=IMPORTANT)


@on("container.build.reviewed")
def reviewed(ctx: Context, event: Any) -> None:
    build = store().builds.get(event.build)
    note = event.note or (build.note if build is not None else "")
    title = {APPROVE: _("Your %(what)s is ready"),
             REJECT: _("Your request for a %(what)s was declined"),
             RETURN: _("Your request for a %(what)s needs changes")}.get(event.action)
    if title is None:
        return
    from ..application import templates

    t = templates.template_of(build) if build is not None else None
    notifications.notify(ctx, [event.person], f"container.build_{event.action}",
                         title % {"what": (t.name if t else "") or _("place")}, body=note,
                         container=event.container, channels=IMPORTANT)


PLUGINS: list[Any] = []
LISTENERS = [removed, decided, reviewed]
