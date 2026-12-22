"""Telling a member a card was given to them, where notifications is installed (type ``pipelines.assigned``)."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("pipelines.card.assigned")
def assigned(ctx: Context, event: Any) -> None:
    c = store().cards.get(event.card)
    if c is None or event.owner is None or event.owner == event.by:
        return
    p = store().pipelines.get(c.pipeline_id)
    with system_context(c.container_id) as there:
        notifications.notify(there, [event.owner], "pipelines.assigned",
                             _("For you in %(pipeline)s: %(card)s") % {"pipeline": p.name if p else "",
                                                                       "card": c.title},
                             link=f"/pipelines/{c.pipeline_id}/cards/{c.id}", container=c.container_id)


PLUGINS: list[Any] = []
LISTENERS = [assigned]
