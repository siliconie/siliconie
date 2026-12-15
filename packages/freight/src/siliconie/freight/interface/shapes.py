"""How bookings are shown."""
from __future__ import annotations

from typing import Any

from siliconie.geo.interface import api as geo

from ..domain import entities as e


def booking(b: e.Booking) -> dict[str, Any]:
    return {"id": b.id, "carrier": b.container_id, "shipper": b.shipper_id, "departure": b.departure_id,
            "mode": b.mode, "reference": b.reference, "description": b.description, "kg": str(b.kg),
            "m3": str(b.m3), "pieces": b.pieces, "dangerous": b.dangerous, "value": str(b.value),
            "currency": b.currency, "consignee_name": b.consignee_name, "consignee_phone": b.consignee_phone,
            "origin": b.origin, "destination": b.destination, "departs_at": b.departs_at, "status": b.status,
            "bill_number": b.bill_number or None, "charge": str(b.charge), "steps": b.steps, "note": b.note,
            "created_at": b.created_at}


def tracked(b: e.Booking) -> dict[str, Any]:
    """What anyone with the bill number sees: no names, phones, cargo or money."""
    return {"bill_number": b.bill_number, "mode": b.mode, "status": b.status, "from": geo.public(b.origin),
            "to": geo.public(b.destination), "departs_at": b.departs_at,
            "steps": [{"status": s["status"], "at": s["at"]} for s in b.steps]}


def named(found: Any, *fields: str) -> Any:
    """Adds each place's name beside its id (``<field>_name``), where the platform keeps places: one lookup."""
    from siliconie.kernel import ConfigurationError, registry

    try:
        registry.contract("container.store")  # declared only where the container package is installed
    except ConfigurationError:
        return found
    from siliconie.container.interface import api as containers

    add = getattr(containers, "with_names", None)
    return add(found, *fields) if add else found
