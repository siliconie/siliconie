"""Telling people, where notifications is installed: who is given a task, its creator when it is done, and the
people doing it the day before it is due."""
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
            notifications.notify(there, people, "tasks.task", title, body=body, link=link, container=place)


@on("tasks.assigned")
def assigned(ctx: Context, event: Any) -> None:
    t = store().tasks.get(event.task)
    if t is not None:
        _tell(t.container_id, [p for p in event.people if p != event.by], _("New task for you: %(title)s") % {
            "title": t.title}, f"/tasks/{t.id}", _("Due %(day)s") % {"day": t.due_on} if t.due_on else "")


@on("tasks.changed")
def changed(ctx: Context, event: Any) -> None:
    t = store().tasks.get(event.task)
    if t is not None and event.status == e.DONE and t.created_by not in (None, event.by):
        _tell(t.container_id, [t.created_by], _("Done: %(title)s") % {"title": t.title}, f"/tasks/{t.id}")


@on("tasks.due")
def due(ctx: Context, event: Any) -> None:
    t = store().tasks.get(event.task)
    if t is not None:
        _tell(t.container_id, t.assignees, _("Due tomorrow: %(title)s") % {"title": t.title}, f"/tasks/{t.id}")


PLUGINS: list[Any] = []
LISTENERS = [assigned, changed, due]
