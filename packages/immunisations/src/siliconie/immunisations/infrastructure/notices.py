"""Reminders through notifications, where it is installed."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import plugin
from siliconie.notifications.interface import api as notifications

from ..application.ports import Reminders


@plugin("notifications")
class Notify(Reminders):
    def remind(self, ctx: Any, person: UUID, patient_name: str, vaccine: str, dose: int) -> None:
        title = _("%(name)s is due for %(vaccine)s dose %(dose)s") % {"name": patient_name, "vaccine": vaccine,
                                                                       "dose": dose}
        notifications.notify(ctx, [person], "immunisations.due", title, link="/immunisations",
                             container=ctx.container.id)


PLUGINS: list[Any] = [Notify]
LISTENERS: list[Any] = []
