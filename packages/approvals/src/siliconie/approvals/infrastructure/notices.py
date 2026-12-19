"""Telling people what waits for them, and how their requests ended, through notifications. Types start with
``approvals.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application import people
from ..application.ports import store, subject_of
from ..domain import entities as e
from ..domain.errors import Refused


def _link(ctx: Any, request: e.Request) -> str:
    try:
        return subject_of(request.subject_type).link(ctx, request.subject_id)
    except Refused:  # its package is no longer installed
        return ""


@on("approvals.request.waiting")
def waiting(ctx: Context, event: Any) -> None:
    request = store().requests.get(event.request)
    if request is None or request.step is None or request.current + 1 != event.step:
        return  # it moved on before this was heard
    with system_context(request.container_id) as there:
        who = people.deciders(there, request.step, request.barred)
        if who:
            notifications.notify(there, who, "approvals.waiting",
                                 _("Waiting for your approval: %(title)s") % {"title": request.title},
                                 body=request.note, link=_link(there, request), container=request.container_id)


@on("approvals.request.finished")
def finished(ctx: Context, event: Any) -> None:
    request = store().requests.get(event.request)
    if request is None or request.asked_by is None or request.status == e.WITHDRAWN or not request.steps:
        return
    approved = request.status == e.APPROVED
    title = _("Approved: %(title)s") if approved else _("Not approved: %(title)s")
    said = "" if approved else next((d.note for d in store().decisions.of_request(request.id)
                                     if d.answer == e.REJECT), "")
    with system_context(request.container_id) as there:
        notifications.notify(there, [request.asked_by], f"approvals.{request.status}",
                             title % {"title": request.title}, body=said, link=_link(there, request),
                             container=request.container_id)


LISTENERS = [waiting, finished]
