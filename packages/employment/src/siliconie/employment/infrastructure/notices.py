"""Telling people, where notifications is installed: an employee about a warning they were given
(``employment.warning``), a manager that a contract ends soon (``employment.contract_ending``)."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


@on("employment.warning.issued")
def warned(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], "employment.warning", _("You were given a warning"),
                             body=_("Open it to read it and say you have."), link="/me/employment",
                             container=event.container)


@on("employment.contract.ending")
def ending(ctx: Context, event: Any) -> None:
    if event.manager is None:
        return
    who = identity.actors([event.person]).get(event.person)
    with system_context(event.container) as there:
        notifications.notify(there, [event.manager], "employment.contract_ending",
                             _("%(name)s's contract ends on %(day)s") % {"name": who.display_name if who else "",
                                                                         "day": event.end_on},
                             link=f"/employment/{event.employment}", container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [warned, ending]
