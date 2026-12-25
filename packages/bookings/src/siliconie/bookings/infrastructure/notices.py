"""Where notifications is installed: telling people their booking is confirmed, declined or cancelled, and
reminding them the day before."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications


def _tell(event: Any, kind: str, title: str) -> None:
    if event.person is None:
        return
    with system_context(event.container) as there:
        notifications.notify(there, [event.person], kind, title % {"service": event.service, "when": event.when},
                             link=f"/bookings/{event.booking}", container=event.container)


@on("bookings.confirmed")
def confirmed(ctx: Context, event: Any) -> None:
    _tell(event, "bookings.confirmed", _("Booked: %(service)s on %(when)s"))


@on("bookings.declined")
def declined(ctx: Context, event: Any) -> None:
    _tell(event, "bookings.declined", _("Your booking for %(service)s on %(when)s was declined"))


@on("bookings.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    if not event.by_person:
        _tell(event, "bookings.cancelled", _("Your booking for %(service)s on %(when)s was cancelled"))


@on("bookings.reminder")
def reminder(ctx: Context, event: Any) -> None:
    _tell(event, "bookings.reminder", _("Reminder: %(service)s on %(when)s"))


PLUGINS: list[Any] = []
LISTENERS = [confirmed, declined, cancelled, reminder]
