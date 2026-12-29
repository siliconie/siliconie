"""Telling people about their roles, and a place's owners about their place, through notifications (when
installed): staff opening access, a role given, suspended, restored or taken away, and the place itself being
suspended, archived or made active again. Roles that come with joining a place are not told: joining is."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..application.ports import now, platform_root, ref, store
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


def _what(event: Any) -> str:
    """The change in a few words: the operation's name made readable, and what it touched."""
    what = event.operation.replace("_", " ").replace(".", " · ")
    if event.resource_type and event.resource_id:
        what += f" ({event.resource_type.split('.')[-1].replace('_', ' ')} {event.resource_id[:12]})"
    return what


def _staff_told(platform: Any, actor: Any) -> list:
    from siliconie.kernel.settings import resolve

    codes = resolve("authority.staff_changes.told", ref(platform)) or []
    found: set = set()
    for role in store().roles.platform():
        if role.code in codes and not role.retired:
            found |= {a.person_id for a in store().assignments.of_role(role.id, platform) if a.is_effective(now())}
    return sorted(found - {actor})


@on("kernel.change.told")
def staff_changed(ctx: Context, event: Any) -> None:
    """Platform staff changed something inside a place: its owners are told of every change, and the platform roles
    the settings name of the important ones (money, members, keys, the place's state, its settings)."""
    from siliconie.identity.interface import api as identity
    from siliconie.kernel.settings import resolve

    where = ref(event.container)
    place = where.boundary
    who = identity.actor(event.actor)
    name = who.display_name if who else _("Platform staff")
    what = _what(event)
    owners = [p for p in _owners(place) if p != event.actor]
    if owners:
        notifications.notify(ctx, owners, "authority.staff_change",
                             _("%(name)s from the platform made a change in %(place)s")
                             % {"name": name, "place": _place(place)},
                             body=what, container=place, channels=("email",))
    platform = platform_root()
    important = resolve("authority.staff_changes.important", ref(platform)) if platform else None
    if platform is None or not any(event.operation.startswith(p) for p in (important or ())):
        return
    staff = [p for p in _staff_told(platform, event.actor) if p not in owners]
    if staff:
        notifications.notify(ctx, staff, "authority.staff_change_important",
                             _("%(name)s made a change in %(place)s") % {"name": name, "place": _place(place)},
                             body=what, container=platform, channels=IMPORTANT)


PLUGINS: list[Any] = []
LISTENERS = [opened, granted, revoked, suspended, restored, place_status, staff_changed]
