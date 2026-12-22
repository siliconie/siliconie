"""Telling people, where notifications is installed: who is enrolled, managers of requests, people of the answer and
of training due in a week, and how they did."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


def _tell(place: Any, person: Any, title: str, link: str) -> None:
    if person is not None:
        with system_context(place) as there:
            notifications.notify(there, [person], "training.update", title, link=link, container=place)


def _title(enrolment: Any) -> str:
    x = store().enrolments.get(enrolment)
    c = store().courses.get(x.course_id) if x else None
    return c.title if c else ""


@on("training.enrolled")
def enrolled(ctx: Context, event: Any) -> None:
    _tell(event.container, event.person, _("You are enrolled in %(course)s") % {"course": _title(event.enrolment)},
          f"/training/enrolments/{event.enrolment}")


@on("training.requested")
def requested(ctx: Context, event: Any) -> None:
    _tell(event.container, event.manager, _("A request to join %(course)s") % {"course": _title(event.enrolment)},
          f"/training/team/{event.enrolment}")


@on("training.decided")
def decided(ctx: Context, event: Any) -> None:
    if event.status == "declined":
        title = _("Your request to join %(course)s was declined")
    else:
        title = _("Your request to join %(course)s was approved")
    _tell(event.container, event.person, title % {"course": _title(event.enrolment)},
          f"/training/enrolments/{event.enrolment}")


@on("training.finished")
def finished(ctx: Context, event: Any) -> None:
    title = _("You passed %(course)s") if event.status == "completed" else _("You did not pass %(course)s")
    _tell(event.container, event.person, title % {"course": _title(event.enrolment)},
          f"/training/enrolments/{event.enrolment}")


@on("training.due")
def due(ctx: Context, event: Any) -> None:
    _tell(event.container, event.person, _("%(course)s is due in a week") % {"course": _title(event.enrolment)},
          f"/training/enrolments/{event.enrolment}")


PLUGINS: list[Any] = []
LISTENERS = [enrolled, requested, decided, finished, due]
