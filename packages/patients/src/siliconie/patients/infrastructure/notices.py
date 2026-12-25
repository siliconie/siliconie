"""Telling a patient, where notifications is installed, when their record is linked to their account."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("patients.linked")
def linked(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "patients.record", _("Your health record is linked"),
                             body=_("You can see your record and who has looked at it."),
                             link=f"/patients/{event.patient}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [linked]
