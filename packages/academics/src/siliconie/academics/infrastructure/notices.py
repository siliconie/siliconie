"""Telling a teacher, where notifications is installed, that they were given a class or a subject to teach."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("academics.teacher.assigned")
def assigned(ctx: Context, event: Any) -> None:
    c = store().classes.get(event.class_id)
    if c is None or event.by == event.teacher:
        return
    if event.subject is None:
        title = _("You are the class teacher of %(class)s") % {"class": c.name}
    else:
        s = store().subjects.get(event.subject)
        title = _("You teach %(subject)s to %(class)s") % {"subject": s.name if s else "", "class": c.name}
    with system_context(event.container) as there:
        notifications.notify(there, [event.teacher], "academics.teaching", title, link=f"/academics/classes/{c.id}",
                             container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [assigned]
