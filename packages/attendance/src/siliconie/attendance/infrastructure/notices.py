"""Telling people, where notifications is installed: a manager that overtime was asked for or a timesheet sent
(``attendance.asked``), and the person how it was decided (``attendance.decided``)."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("attendance.asked")
def asked(ctx: Context, event: Any) -> None:
    if event.approver is None:
        return
    who = identity.actors([event.person]).get(event.person)
    name = who.display_name if who else ""
    title = (_("%(name)s asks for overtime") if event.what == "overtime" else
             _("%(name)s sent a timesheet")) % {"name": name}
    with system_context(event.container) as there:
        notifications.notify(there, [event.approver], "attendance.asked", title,
                             link=f"/attendance/team/{event.what}/{event.id}", container=event.container)


@on("attendance.decided")
def decided(ctx: Context, event: Any) -> None:
    if event.by == event.person:
        return
    approved = event.status == "approved"
    if event.what == "overtime":
        title = _("Your overtime was approved") if approved else _("Your overtime was not approved")
    else:
        title = _("Your timesheet was approved") if approved else _("Your timesheet was sent back")
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "attendance.decided", title,
                             link=f"/attendance/mine/{event.what}/{event.id}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [asked, decided]
