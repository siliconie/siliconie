"""Shipments as things tracking follows. A shipment belongs to the shop that sent it. Its recipient, its driver
and the staff who send or dispatch it (at the shop, or at the carrier) may follow it; only its driver says where
it is, and only while it is with them."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from siliconie.kernel import allowed, plugin, registry

from siliconie.tracking.interface.api import Subject

from ..application.ports import SHIPMENT, as_uuid, store
from ..domain import entities as e

SHIP, DISPATCH = "logistics.ship", "logistics.dispatch"  # as interface.manage names them


def _shipment(subject_id: Any) -> e.Shipment | None:
    try:
        return store().shipments.get(as_uuid(subject_id))
    except ValueError:
        return None


def _driver_is(ctx: Any, s: e.Shipment) -> bool:
    driver = store().drivers.get(s.driver_id) if s.driver_id else None
    return driver is not None and driver.active and driver.person == ctx.actor.id


def _staff(ctx: Any, place: UUID | None, permissions: tuple[str, ...]) -> bool:
    there = registry.one("kernel.container_directory").resolve(place) if place else None
    if there is None:
        return False
    here = dataclasses.replace(ctx, container=there)
    return any(allowed(here, p) for p in permissions)


@plugin("logistics_shipment", default=True)
class Shipments(Subject):
    type = SHIPMENT

    def place(self, subject_id: str) -> UUID | None:
        s = _shipment(subject_id)
        return s.shipper_id if s else None

    def can_follow(self, ctx: Any, subject_id: str) -> bool:
        s = _shipment(subject_id)
        if s is None or ctx.actor.anonymous:
            return False
        return (ctx.actor.id == s.recipient or _driver_is(ctx, s) or _staff(ctx, s.shipper_id, (SHIP, DISPATCH))
                or _staff(ctx, s.carrier_id, (DISPATCH,)))

    def can_report(self, ctx: Any, subject_id: str) -> bool:
        s = _shipment(subject_id)
        return s is not None and not ctx.actor.anonymous and _driver_is(ctx, s)

    def live(self, subject_id: str) -> bool:
        s = _shipment(subject_id)
        return s is not None and s.status in e.LIVE
