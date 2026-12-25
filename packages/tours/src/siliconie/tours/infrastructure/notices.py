"""Where notifications is installed: telling travellers how their booking stands, and when a departure is off."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as lazy

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

TITLES = {
    "held": lazy("%(tour)s: pay the deposit to keep your places (%(reference)s)"),
    "confirmed": lazy("%(tour)s is confirmed (%(reference)s)"),
    "paid": lazy("%(tour)s is paid in full (%(reference)s)"),
    "declined": lazy("%(tour)s: your request was declined (%(reference)s)"),
    "cancelled": lazy("%(tour)s: your booking was cancelled (%(reference)s)"),
}


@on("tours.booking.changed")
def changed(ctx: Context, event: Any) -> None:
    title = TITLES.get(event.status)
    if title is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], f"tours.booking.{event.status}",
                             str(title) % {"tour": event.tour_title, "reference": event.reference},
                             body=event.note or "", link=f"/tours/bookings/{event.booking}",
                             container=event.container)


@on("tours.departure.cancelled")
def departure_cancelled(ctx: Context, event: Any) -> None:
    if not event.people:
        return
    with system_context(event.container) as there:
        notifications.notify(there, list(event.people), "tours.departure.cancelled",
                             _("%(tour)s on %(day)s is called off; what you paid is sent back")
                             % {"tour": event.tour_title, "day": event.starts_on}, container=event.container)


@on("tours.departure.soon")
def soon(ctx: Context, event: Any) -> None:
    if not event.people:
        return
    with system_context(event.container) as there:
        notifications.notify(there, list(event.people), "tours.departure.soon",
                             _("%(tour)s sets off on %(day)s") % {"tour": event.tour_title, "day": event.starts_on},
                             container=event.container)


PLUGINS: list[Any] = []
LISTENERS = [changed, departure_cancelled, soon]
