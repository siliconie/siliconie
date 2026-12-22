"""Telling people, where notifications is installed: a manager that someone asked for leave
(``leave.requested``), and the person how it was decided (``leave.decided``)."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("leave.requested")
def requested(ctx: Context, event: Any) -> None:
    r = store().requests.get(event.request)
    if r is None or event.approver is None or r.status != "pending":
        return
    who = identity.actors([r.person_id]).get(r.person_id)
    with system_context(r.container_id) as there:
        notifications.notify(there, [event.approver], "leave.requested",
                             _("%(name)s asks for leave, %(start)s to %(end)s") % {
                                 "name": who.display_name if who else "", "start": r.start_on, "end": r.end_on},
                             link=f"/leave/team/{r.id}", container=r.container_id)


@on("leave.decided")
def decided(ctx: Context, event: Any) -> None:
    r = store().requests.get(event.request)
    if r is None or event.status == "cancelled" or event.by == r.person_id:
        return
    title = _("Your leave was approved") if event.status == "approved" else _("Your leave was not approved")
    with system_context(r.container_id) as there:
        notifications.notify(there, [r.person_id], "leave.decided", title,
                             body=r.decision_note, link=f"/leave/mine/{r.id}", container=r.container_id)


PLUGINS: list[Any] = []
LISTENERS = [requested, decided]
