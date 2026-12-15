"""A driver's round: several shipments given to one driver at once, and a trip (routing) that picks them up where
they start and drops each off, nearest first. As the driver moves each shipment on, its stops move on too."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, Invalid

from siliconie.geo.interface import api as geo
from siliconie.routing.interface import api as routing

from . import shipments
from .ports import SHIPMENT

MAX_SHIPMENTS = 50


def _where(address: dict[str, Any]) -> dict[str, Any] | None:
    """An address a stop can have; the origin of a shop that gave none is only its name, and gets no stop."""
    try:
        return geo.address(address, "address")
    except Invalid:
        return None


def plan(ctx: Context, driver: Any, shipment_ids: list[Any], *, vehicle: Any = None, name: str = "",
         optimise: bool = True) -> dict[str, Any]:
    """Give the shipments to the driver (each as ``logistics.shipment.assign`` would) and plan their trip."""
    wanted = list(dict.fromkeys(str(x) for x in shipment_ids or []))
    if not wanted or len(wanted) > MAX_SHIPMENTS:
        raise Invalid(fields={"shipments": "required" if not wanted else "too_many"})
    given = [shipments.assign(ctx, sid, driver, vehicle) for sid in wanted]
    pickups: dict[str, tuple[dict[str, Any], list[str]]] = {}
    for s in given:
        where = _where(s.origin)
        if where is not None:
            key = repr(sorted(where.items()))
            pickups.setdefault(key, (where, []))[1].append(str(s.id))
    stops = [{"kind": routing.PICKUP, "address": where, "subject_type": SHIPMENT, "subject_ids": ids}
             for where, ids in pickups.values()]
    stops += [{"kind": routing.DROPOFF, "address": s.destination, "subject_type": SHIPMENT,
               "subject_ids": [str(s.id)], "note": s.tracking_code} for s in given]
    return routing.plan(ctx.container.id, {"name": name, "crew": given[0].driver_id, "asset": given[0].vehicle_id,
                                           "stops": stops, "optimise": optimise},
                        by=ctx.actor.id if ctx.actor else None)
