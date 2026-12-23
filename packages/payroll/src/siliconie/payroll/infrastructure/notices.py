"""Telling people their payslip is ready, never how much. Types start with ``payroll.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store


@on("payroll.run.approved")
def approved(ctx: Context, event: Any) -> None:
    r = store().runs.get(event.run)
    if r is None:
        return
    people = [p.person_id for p in store().payslips.of_run(r.id)]
    if people:
        with system_context(r.container_id) as there:
            notifications.notify(there, people, "payroll.payslip", _("Your payslip is ready"),
                                 body=_("For %(start)s to %(end)s.") % {"start": date_format(r.start_on, "j F"),
                                                                       "end": date_format(r.end_on, "j F Y")},
                                 link="/payslips", container=r.container_id)


PLUGINS: list[Any] = []
LISTENERS = [approved]
