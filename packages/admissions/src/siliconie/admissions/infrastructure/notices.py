"""Telling whoever applied, where notifications is installed, what was decided."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store

TITLES = {
    "waitlisted": lambda: _("%(name)s is on the waiting list for %(intake)s"),
    "offered": lambda: _("%(name)s is offered a place in %(intake)s"),
    "rejected": lambda: _("%(name)s was not offered a place in %(intake)s"),
    "admitted": lambda: _("%(name)s is admitted to %(intake)s"),
    "expired": lambda: _("The offer to %(name)s for %(intake)s ran out"),
}


@on("admissions.decided")
def decided(ctx: Context, event: Any) -> None:
    a = store().applications.get(event.application)
    if a is None or event.status not in TITLES or event.by == a.applied_by:
        return
    i = store().intakes.get(a.intake_id)
    title = TITLES[event.status]() % {"name": a.name, "intake": i.name if i else ""}
    body = a.reason if event.status == "rejected" else ""
    with system_context(a.container_id) as there:
        notifications.notify(there, [a.applied_by], "admissions.application", title, body=body,
                             link=f"/admissions/mine/{a.id}", container=a.container_id)


PLUGINS: list[Any] = []
LISTENERS = [decided]
