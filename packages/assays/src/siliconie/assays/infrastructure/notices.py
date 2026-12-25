"""Where notifications is installed: telling whoever recorded an assay that someone checked it."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("assays.checked")
def checked(ctx: Context, event: Any) -> None:
    if event.recorded_by is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.recorded_by], "assays.checked",
                             _("Your assay of %(what)s was checked") % {"what": event.subject_label},
                             link=f"/assays/{event.assay}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [checked]
