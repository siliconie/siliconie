"""Telling a place's stock keepers when stock runs low, runs out or is about to expire, and buyers when their digital
goods are ready, through notifications. Types start with ``inventory.``, so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

STOCK_ROLES = {"owner", "manager", "stock_keeper"}
ITEM = "/places/{place}/inventory/{item}"  # where the place sees an item
MINE = "/digital"  # where a buyer finds what they were handed


def _keepers(place: UUID) -> list[UUID]:
    """The place's members who look after its stock."""
    from siliconie.authority.interface import api as authority
    from siliconie.container.interface import api as containers

    return [p for p in containers.member_ids(place, limit=2000) if STOCK_ROLES & set(authority.roles_of(p, place))]


def _tell_keepers(ctx: Context, event: Any, kind: str, title: str, body: str) -> None:
    people = _keepers(event.container)
    if people:
        notifications.notify(ctx, people, f"inventory.{kind}", title, body=body,
                             link=ITEM.format(place=event.container, item=event.item), container=event.container)


@on("inventory.stock.low")
def low(ctx: Context, event: Any) -> None:
    _tell_keepers(ctx, event, "stock_low", _("Running low: %(title)s") % {"title": event.title},
                  _("%(on_hand)s left; the reorder level is %(level)s.") % {"on_hand": event.on_hand,
                                                                           "level": event.reorder_level})


@on("inventory.stock.out")
def out(ctx: Context, event: Any) -> None:
    _tell_keepers(ctx, event, "stock_out", _("Out of stock: %(title)s") % {"title": event.title},
                  _("Nothing is left on hand."))


@on("inventory.batch.expiring")
def expiring(ctx: Context, event: Any) -> None:
    _tell_keepers(ctx, event, "batch_expiring", _("Expiring: %(title)s") % {"title": event.title},
                  _("Lot %(lot)s expires on %(day)s; %(on_hand)s left.") % {"lot": event.lot,
                                                                           "day": event.expiry_date,
                                                                           "on_hand": event.on_hand})


@on("inventory.delivered")
def delivered(ctx: Context, event: Any) -> None:
    from ..application.ports import store

    item = store().items.get(event.item)
    notifications.notify(ctx, [event.person], "inventory.delivered",
                         _("Ready: %(title)s") % {"title": item.title if item else ""},
                         body=_("Open it among your digital goods."), link=MINE, container=event.container)


LISTENERS = [low, out, expiring, delivered]
