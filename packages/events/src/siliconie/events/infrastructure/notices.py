"""Telling people, where notifications is installed: their seat confirmed, the event moved, starting tomorrow,
called off, or their seat cancelled."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


def _tell(place: Any, people: list[Any], title: str, link: str, body: str = "") -> None:
    people = [p for p in dict.fromkeys(people) if p is not None]
    if people:
        with system_context(place) as there:
            notifications.notify(there, people, "events.event", title, body=body, link=link, container=place)


def _holders(event_id: Any, statuses: tuple[str, ...] = (e.CONFIRMED,)) -> list[Any]:
    return [r.person_id for r in store().registrations.of_event(event_id, statuses)]


@on("events.registered")
def registered(ctx: Context, event: Any) -> None:
    ev = store().events.get(event.event)
    if ev is not None and event.person is not None:
        _tell(ev.container_id, [event.person], _("You're registered: %(title)s") % {"title": ev.title},
              f"/events/{ev.id}", _("Show your pass at the door."))


@on("events.moved")
def moved(ctx: Context, event: Any) -> None:
    ev = store().events.get(event.event)
    if ev is not None:
        _tell(ev.container_id, _holders(ev.id), _("Changed: %(title)s") % {"title": ev.title}, f"/events/{ev.id}",
              _("Its time or place changed. Check the details."))


@on("events.starting")
def starting(ctx: Context, event: Any) -> None:
    ev = store().events.get(event.event)
    if ev is not None:
        _tell(ev.container_id, _holders(ev.id), _("Tomorrow: %(title)s") % {"title": ev.title}, f"/events/{ev.id}")


@on("events.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    ev = store().events.get(event.event)
    if ev is not None:
        _tell(ev.container_id, _holders(ev.id, (e.WITHDRAWN,)), _("Called off: %(title)s") % {"title": ev.title},
              f"/events/{ev.id}", ev.reason)


@on("events.withdrawn")
def withdrawn(ctx: Context, event: Any) -> None:
    ev = store().events.get(event.event)
    if ev is not None and event.person is not None:
        _tell(ev.container_id, [event.person], _("Your seat was cancelled: %(title)s") % {"title": ev.title},
              f"/events/{ev.id}")


PLUGINS: list[Any] = []
LISTENERS = [registered, moved, starting, cancelled, withdrawn]
