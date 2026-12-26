"""Telling people, where notifications is installed: a defect given to them, a fix to check, a dispute, and a
defect they raised that is closed."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


def _tell(event: Any, who: Any, title: str, body: str = "") -> None:
    if who is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [who], "defects.defect", title, body=body, link=f"/defects/{event.defect}",
                             container=event.container)


@on("defects.assigned")
def assigned(ctx: Context, event: Any) -> None:
    d = store().defects.get(event.defect)
    if d is not None:
        due = _(" by %(day)s") % {"day": d.due_on} if d.due_on else ""
        _tell(event, event.to, _("Defect for you to fix%(due)s: %(title)s") % {"due": due, "title": d.title},
              d.location)


@on("defects.fixed")
def fixed(ctx: Context, event: Any) -> None:
    d = store().defects.get(event.defect)
    if d is not None and d.raised_by != d.fixed_by:
        _tell(event, d.raised_by, _("Defect fixed, to check: %(title)s") % {"title": d.title}, d.fix_note)


@on("defects.disputed")
def disputed(ctx: Context, event: Any) -> None:
    d = store().defects.get(event.defect)
    if d is not None:
        _tell(event, d.raised_by, _("Defect disputed: %(title)s") % {"title": d.title}, d.disputed)


@on("defects.closed")
def closed(ctx: Context, event: Any) -> None:
    d = store().defects.get(event.defect)
    if d is not None and event.raised_by != d.closed_by:
        _tell(event, event.raised_by, _("Defect closed: %(title)s") % {"title": d.title})


PLUGINS: list[Any] = []
LISTENERS = [assigned, fixed, disputed, closed]
