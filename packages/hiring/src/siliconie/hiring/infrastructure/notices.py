"""Telling people, where notifications is installed: the hiring manager of new applications, interviewers when
they are booked, and candidates with an account when they get an offer or their application ends."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


def _tell(place: Any, people: list[Any], title: str, link: str) -> None:
    if people:
        with system_context(place) as there:
            notifications.notify(there, people, "hiring.update", title, link=link, container=place)


@on("hiring.applied")
def applied(ctx: Context, event: Any) -> None:
    if event.manager is not None:
        o = store().openings.get(event.opening)
        _tell(event.container, [event.manager], _("New application for %(title)s") % {"title": o.title if o else ""},
              f"/hiring/applications/{event.application}")


@on("hiring.interview.scheduled")
def scheduled(ctx: Context, event: Any) -> None:
    _tell(event.container, list(event.interviewers), _("You have an interview to hold"),
          f"/hiring/interviews/{event.interview}")


@on("hiring.offer.sent")
def offered(ctx: Context, event: Any) -> None:
    if event.person is not None:
        _tell(event.container, [event.person], _("You have a job offer"), f"/hiring/offers/{event.offer}")


@on("hiring.moved")
def moved(ctx: Context, event: Any) -> None:
    if event.status not in (e.REJECTED, e.HIRED):
        return
    a = store().applications.get(event.application)
    c = store().candidates.get(a.candidate_id) if a else None
    if c is not None and c.person_id is not None:
        title = _("Your application was not taken forward") if event.status == e.REJECTED else \
            _("Welcome aboard: you were hired")
        _tell(event.container, [c.person_id], title, "/hiring/mine")


PLUGINS: list[Any] = []
LISTENERS = [applied, scheduled, offered, moved]
