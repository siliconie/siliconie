"""Telling a student's guardians with accounts, where notifications is installed, that they were marked absent."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("registers.absent")
def absent(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        if not there.settings("registers.tell_guardians"):
            return
        s = enrolment.student(event.student)
        people = [g["person"] for g in enrolment.guardians(event.student) if g["person"]]
        if s is None or not people:
            return
        notifications.notify(there, list(dict.fromkeys(people)), "registers.absent",
                             _("%(name)s was absent on %(day)s") % {"name": s["name"], "day": event.day},
                             link=f"/registers/mine/{s['id']}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [absent]
