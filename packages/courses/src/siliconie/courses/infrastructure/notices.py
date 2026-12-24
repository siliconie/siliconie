"""Telling a learner, where notifications is installed, that they finished a course."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("courses.completed")
def completed(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "courses.completed",
                             _("You finished %(title)s") % {"title": event.title},
                             link=f"/courses/{event.course}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [completed]
