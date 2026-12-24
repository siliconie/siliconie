"""Telling people, where notifications is installed: someone added to a team, the team when a milestone is reached
or the project's status changes, and the leads when a risk or issue is raised."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


def _tell(place: Any, people: list[Any], title: str, link: str, body: str = "", by: Any = None) -> None:
    people = [p for p in dict.fromkeys(people) if p is not None and p != by]
    if people:
        with system_context(place) as there:
            notifications.notify(there, people, "projects.project", title, body=body, link=link, container=place)


def _team(project_id: Any) -> list[Any]:
    return [x.person_id for x in store().members.of(project_id)]


@on("projects.member.added")
def added(ctx: Context, event: Any) -> None:
    p = store().projects.get(event.project)
    if p is not None:
        _tell(p.container_id, [event.person], _("You joined the project %(name)s") % {"name": p.name},
              f"/projects/{p.id}", by=event.by)


@on("projects.milestone.reached")
def reached(ctx: Context, event: Any) -> None:
    p = store().projects.get(event.project)
    m = store().milestones.get(event.milestone)
    if p is not None and m is not None:
        _tell(p.container_id, _team(p.id), _("Milestone reached in %(name)s: %(title)s") % {
            "name": p.name, "title": m.title}, f"/projects/{p.id}")


@on("projects.status.changed")
def status(ctx: Context, event: Any) -> None:
    p = store().projects.get(event.project)
    if p is not None and event.status in (e.ACTIVE, e.ON_HOLD, e.COMPLETED, e.CANCELLED):
        words = {e.ACTIVE: _("has started"), e.ON_HOLD: _("is on hold"), e.COMPLETED: _("is complete"),
                 e.CANCELLED: _("was called off")}
        _tell(p.container_id, _team(p.id), _("%(name)s %(what)s") % {"name": p.name, "what": words[event.status]},
              f"/projects/{p.id}", by=event.by)


@on("projects.risk.raised")
def raised(ctx: Context, event: Any) -> None:
    p = store().projects.get(event.project)
    r = store().risks.get(event.risk)
    if p is not None and r is not None:
        leads = [x.person_id for x in store().members.of(p.id) if x.role == e.LEAD]
        title = _("New issue in %(name)s: %(title)s") if r.kind == e.ISSUE else _("New risk in %(name)s: %(title)s")
        _tell(p.container_id, [*leads, r.owner_id], title % {"name": p.name, "title": r.title}, f"/projects/{p.id}",
              by=r.raised_by)


PLUGINS: list[Any] = []
LISTENERS = [added, reached, status, raised]
