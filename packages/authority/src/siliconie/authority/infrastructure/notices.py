"""Telling a place's owners when platform staff open access to it, through notifications (when installed)."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain.entities import OWNER_ROLE



def _owners(container: Any) -> list:
    roles = store().roles.by_code(OWNER_ROLE, [container])
    found = []
    for role in roles:
        found += [a.person_id for a in store().assignments.of_role(role.id, container)]
    return sorted(set(found))


@on("authority.crossing.opened")
def opened(ctx: Context, event: Any) -> None:
    from siliconie.identity.interface import api as identity

    who = identity.actor(event.person)
    owners = [p for p in _owners(event.container) if p != event.person]
    if owners:
        notifications.notify(ctx, owners, "authority.staff_access",
                             _("%(name)s from the platform opened access to your place")
                             % {"name": who.display_name if who else _("Platform staff")},
                             body=event.reason, container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [opened]
