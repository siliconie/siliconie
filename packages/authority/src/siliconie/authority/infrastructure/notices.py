"""Telling people about their roles, and a place's owners about their place, through notifications (when
installed): staff opening access, a role given, suspended, restored or taken away, and the place itself being
suspended, archived or made active again. Roles that come with joining a place are not told: joining is."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain.entities import OWNER_ROLE

IMPORTANT = ("push", "email")  # told on the phone and by email: these matter
TOLD = ("grant", "hand_over", "employment")  # roles someone gave, not those that come with joining


def _owners(container: Any) -> list:
    roles = store().roles.by_code(OWNER_ROLE, [container])
    found = []
    for role in roles:
        found += [a.person_id for a in store().assignments.of_role(role.id, container)]
    return sorted(set(found))



def _place(container: Any) -> str:
    from siliconie.container.interface import api as containers

    return containers.names([container]).get(container) or _("your place")


def _role(code: str, container: Any) -> str:
    found = store().roles.by_code(code, [container])
    label = next((r.label for r in found if r.label), "") if found else ""
    return label or code.replace("_", " ")


@on("authority.crossing.opened")
def opened(ctx: Context, event: Any) -> None:
    from siliconie.identity.interface import api as identity

    who = identity.actor(event.person)
    owners = [p for p in _owners(event.container) if p != event.person]
    if owners:
        notifications.notify(ctx, owners, "authority.staff_access",
                             _("%(name)s from the platform opened access to your place")
                             % {"name": who.display_name if who else _("Platform staff")},
                             body=event.reason, container=event.container, channels=IMPORTANT)


@on("authority.assignment.granted")
def granted(ctx: Context, event: Any) -> None:
    if event.origin not in TOLD:
        return
    notifications.notify(ctx, [event.person], "authority.role_given",
                         _("You now have the %(role)s role at %(place)s")
                         % {"role": _role(event.role, event.container), "place": _place(event.container)},
                         body=_("Sign in with your email address to use it."), container=event.container,
                         channels=IMPORTANT)


def _changed(kind: str, title: str):
    def told(ctx: Context, event: Any) -> None:
        notifications.notify(ctx, [event.person], f"authority.role_{kind}",
                             str(title) % {"role": _role(event.role, event.container), "place": _place(event.container)},
                             container=event.container, channels=IMPORTANT)

    return told


revoked = on("authority.assignment.revoked")(
    _changed("revoked", _l("Your %(role)s role at %(place)s was taken away")))
suspended = on("authority.assignment.suspended")(
    _changed("suspended", _l("Your %(role)s role at %(place)s is suspended")))
restored = on("authority.assignment.restored")(
    _changed("restored", _l("Your %(role)s role at %(place)s is active again")))


@on("container.status_changed")
def place_status(ctx: Context, event: Any) -> None:
    title = {"suspended": _("%(place)s is suspended: nothing can be done in it until it is restored"),
             "archived": _("%(place)s was archived"),
             "active": _("%(place)s is active again")}.get(event.status)
    people = _owners(event.container)
    if title and people and event.before != event.status:
        notifications.notify(ctx, people, f"authority.place_{event.status}", title % {"place": _place(event.container)},
                             container=event.container, channels=IMPORTANT)


PLUGINS: list[Any] = []
LISTENERS = [opened, granted, revoked, suspended, restored, place_status]
