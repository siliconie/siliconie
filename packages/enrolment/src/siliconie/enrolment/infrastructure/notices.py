"""Telling a student and their guardians with accounts, where notifications is installed, which class they are in."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.academics.interface import api as academics
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("enrolment.placed")
def placed(ctx: Context, event: Any) -> None:
    s = store().students.get(event.student)
    c = academics.class_of(event.class_id)
    if s is None or c is None:
        return
    people = [p for p in [s.person_id, *(g.person_id for g in store().guardians.of(s.id))] if p and p != event.by]
    if not people:
        return
    with system_context(event.container) as there:
        notifications.notify(there, list(dict.fromkeys(people)), "enrolment.placed",
                             _("%(name)s is in %(class)s") % {"name": s.name, "class": c["name"]},
                             link=f"/enrolment/mine/{s.id}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [placed]
