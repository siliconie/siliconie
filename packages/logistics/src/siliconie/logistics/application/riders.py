"""Where riders are. A rider on the road shares where they are now and then, which tracking keeps against each
shipment they carry; the carrier's dispatchers see every rider's latest place on one map."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound

from siliconie.tracking.interface import api as tracking

from ..domain import entities as e
from .ports import SHIPMENT, store

MAX_CARRIED = 100


def _carried(drivers: list[UUID]) -> list[e.Shipment]:
    return store().shipments.of_drivers(drivers, None, MAX_CARRIED) if drivers else []


def share(ctx: Context, lat: Any, lng: Any, accuracy_m: Any = None) -> dict[str, Any]:
    """The rider says where they are: kept for each shipment they carry now. Answers how many it was kept for;
    none when they carry nothing."""
    drivers = [d.id for d in store().drivers.of_person(ctx.actor.id) if d.active]
    kept = 0
    for s in _carried(drivers):
        try:
            tracking.report(ctx, SHIPMENT, s.id, lat, lng, accuracy_m)
            kept += 1
        except (Conflict, NotFound):  # moved on, or given to someone else, since it was listed
            continue
    return {"shipments": kept}


def where(place: UUID) -> list[dict[str, Any]]:
    """The place's active riders who carry something now, each with the newest place any of their shipments was
    last seen (None until they share it)."""
    found = []
    for d in store().drivers.of(place):
        if not d.active:
            continue
        carried = _carried([d.id])
        if not carried:
            continue
        seen = [p for p in (tracking.position(SHIPMENT, s.id) for s in carried) if p is not None]
        latest = max(seen, key=lambda p: p["at"]) if seen else None
        found.append({"driver": d.id, "name": d.name, "phone": d.phone, "mode": d.mode, "carrying": len(carried),
                      "position": latest})
    return found
