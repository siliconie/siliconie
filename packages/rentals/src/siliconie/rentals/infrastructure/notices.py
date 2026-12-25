"""Where notifications is installed: telling a tenant with an account when their lease starts and ends."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("rentals.lease.started")
def started(ctx: Context, event: Any) -> None:
    if event.tenant is not None:
        with system_context(event.container) as there:
            notifications.notify(there, [event.tenant], "rentals.lease.started",
                                 _("Your lease of %(unit)s starts on %(day)s") % {"unit": event.unit_name,
                                                                                  "day": event.starts_on},
                                 link=f"/rentals/{event.lease}", container=event.container)


@on("rentals.lease.ended")
def ended(ctx: Context, event: Any) -> None:
    if event.tenant is not None:
        with system_context(event.container) as there:
            notifications.notify(there, [event.tenant], "rentals.lease.ended",
                                 _("Your lease of %(unit)s ended on %(day)s") % {"unit": event.unit_name,
                                                                                "day": event.ended_on},
                                 link=f"/rentals/{event.lease}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [started, ended]
