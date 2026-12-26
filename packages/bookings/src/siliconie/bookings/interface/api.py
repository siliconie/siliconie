"""What other packages may ask of bookings: a booking at a place, and saying its person has come."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import booking as booking_logic
from ..application.ports import refusals, store


def booking(place: UUID, key: UUID) -> dict[str, Any] | None:
    b = store().bookings.get(key)
    if b is None or b.container_id != place:
        return None
    s = store().services.get(b.service_id)
    return {"id": b.id, "status": b.status, "person": b.person_id, "name": b.name, "phone": b.phone,
            "starts_at": b.starts_at, "ends_at": b.ends_at, "service": b.service_id,
            "service_name": s.name if s else "", "resource": b.resource_id}


def arrive(ctx: Any, key: UUID) -> None:
    """The booking's person came: it is done. Refuses one not confirmed, or more than half a day away."""
    with refusals():
        booking_logic.arrive(ctx, key)
