"""What other packages may use of routing.

    from siliconie.routing.interface import api as routing

    trip = routing.plan(place, {"crew": rider_id, "asset": van_id, "optimise": True, "stops": [
        {"kind": "pickup", "address": shop, "subject_type": "logistics.shipment", "subject_ids": [a, b]},
        {"kind": "dropoff", "address": to_a, "subject_type": "logistics.shipment", "subject_ids": [a]},
        {"kind": "dropoff", "address": to_b, "subject_type": "logistics.shipment", "subject_ids": [b]}]})
    routing.settle(ctx, place, "logistics.shipment", a, "dropoff", "done")   # when a is delivered
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import trips
from ..domain.entities import DONE, DROPOFF, PICKUP, SKIPPED, VISIT  # noqa: F401
from . import shapes


def plan(place: UUID, given: dict[str, Any], *, by: UUID | None = None) -> dict[str, Any]:
    """Plan a trip for a place. Raises Invalid naming a wrong field, Conflict for crew or an asset not the
    place's."""
    return shapes.trip(trips.plan(place, given, by=by))


def trip(trip_id: Any, place: UUID | None = None) -> dict[str, Any]:
    """A trip with its stops. Raises NotFound."""
    return shapes.trip(trips.get(trip_id, place))


def settle(ctx: Context, place: UUID, subject_type: str, subject_id: Any, kind: str, status: str,
           reason: str = "") -> int:
    """Move on (``done`` or ``skipped``) the place's open stops of ``kind`` for a subject; how many moved."""
    return trips.settle(ctx, place, subject_type, subject_id, kind, status, reason)
