"""Telling people how shipments go, through notifications: carriers of what they are offered, drivers of what they
are given, and recipients of where their goods are. Types start with ``logistics.``, so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..domain import entities as e

DISPATCHERS = {"owner", "manager", "dispatcher"}
TRACK = "/track/{code}"


def dispatchers(place: UUID) -> list[UUID]:
    from siliconie.authority.interface import api as authority
    from siliconie.container.interface import api as containers

    return [p for p in containers.member_ids(place, limit=2000) if DISPATCHERS & set(authority.roles_of(p, place))]


@on("logistics.shipment.offered")
def offered(ctx: Context, event: Any) -> None:
    people = dispatchers(event.carrier)
    if people:
        notifications.notify(ctx, people, "logistics.offered",
                             _("A delivery to take: %(code)s") % {"code": event.tracking_code},
                             link=f"/places/{event.carrier}/deliveries", container=event.carrier)


@on("logistics.shipment.assigned")
def assigned(ctx: Context, event: Any) -> None:
    notifications.notify(ctx, [event.person], "logistics.assigned",
                         _("New delivery for you: %(code)s") % {"code": event.tracking_code},
                         link="/deliveries", container=event.carrier)


def _words(status: str) -> str:
    return {e.PICKED_UP: _("Your delivery %(code)s was picked up"),
            e.IN_TRANSIT: _("Your delivery %(code)s is on its way"),
            e.DELIVERED: _("Your delivery %(code)s arrived"),
            e.FAILED: _("Your delivery %(code)s could not be made")}.get(status, "")


@on("logistics.shipment.moved")
def moved(ctx: Context, event: Any) -> None:
    words = _words(event.status)
    if event.recipient and words:
        notifications.notify(ctx, [event.recipient], "logistics.moved", words % {"code": event.tracking_code},
                             body=event.note if event.status == e.FAILED else "",
                             link=TRACK.format(code=event.tracking_code), container=event.shipper)


LISTENERS = [offered, assigned, moved]

