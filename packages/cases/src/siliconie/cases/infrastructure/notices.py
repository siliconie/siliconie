"""Telling people about cases, where notifications is installed: the handler when one is given to them, those to
escalate to when one is escalated, and the person who raised it when it is resolved. Types start with ``cases.``,
so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


def _tell(c: e.Case, who: list[UUID | None], kind: str, title: str, body: str = "") -> None:
    people = [p for p in dict.fromkeys(who) if p is not None]
    if people:
        with system_context(c.container_id) as there:
            notifications.notify(there, people, f"cases.{kind}", title, body=body, link=f"/cases/{c.id}",
                                 container=c.container_id)


def _escalate_to(c: e.Case) -> list[UUID]:
    with system_context(c.container_id) as there:
        found = there.settings("cases.escalate_to") or []
    out = []
    for raw in found if isinstance(found, list) else []:
        try:
            out.append(UUID(str(raw)))
        except ValueError:
            continue
    return out


def _name(c: e.Case) -> str:
    return f"#{c.number} {c.title}"


@on("cases.case.assigned")
def assigned(ctx: Context, event: Any) -> None:
    c = store().cases.get(event.case)
    if c is not None and event.assignee and event.assignee != event.by:
        _tell(c, [event.assignee], "assigned", _("A case for you: %(case)s") % {"case": _name(c)})


@on("cases.case.escalated")
def escalated(ctx: Context, event: Any) -> None:
    c = store().cases.get(event.case)
    if c is None:
        return
    reason = {e.RESPOND: _("Nobody responded in time."), e.RESOLVE: _("It was not resolved in time.")}
    _tell(c, [c.assignee_id, *_escalate_to(c)], "escalated", _("Escalated: %(case)s") % {"case": _name(c)},
          reason.get(event.missed, ""))


@on("cases.case.moved")
def moved(ctx: Context, event: Any) -> None:
    c = store().cases.get(event.case)
    if c is not None and event.status == e.RESOLVED and c.raised_by and c.raised_by != c.assignee_id:
        _tell(c, [c.raised_by], "resolved", _("Resolved: %(case)s") % {"case": _name(c)}, c.resolution[:500])


PLUGINS: list[Any] = []
LISTENERS = [assigned, escalated, moved]
