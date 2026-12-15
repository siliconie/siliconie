"""How locations, lots, movements and releases are shown. Quantities are decimal strings."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def _n(value) -> str:
    return format(value.normalize(), "f") if value else "0"


def location(x: e.Location) -> dict[str, Any]:
    return {"id": x.id, "code": x.code, "kind": x.kind, "note": x.note}


def lot(x: e.Lot) -> dict[str, Any]:
    return {"id": x.id, "warehouse": x.container_id, "client": x.client_id, "sku": x.sku,
            "description": x.description, "location": x.location_id, "unit": x.unit, "quantity": _n(x.quantity),
            "reserved": _n(x.reserved), "free": _n(x.free), "reference": x.reference,
            "declaration": x.declaration_id, "held": x.held, "received_at": x.received_at}


def movement(x: e.Movement) -> dict[str, Any]:
    return {"id": x.id, "kind": x.kind, "quantity": _n(x.quantity), "from": x.from_location, "to": x.to_location,
            "reference": x.reference, "note": x.note, "at": x.at}


def release(x: e.Release) -> dict[str, Any]:
    return {"id": x.id, "warehouse": x.container_id, "client": x.client_id, "lines": x.lines,
            "deliver_to": x.deliver_to, "reference": x.reference, "note": x.note, "status": x.status,
            "charge": str(x.charge), "created_at": x.created_at, "dispatched_at": x.dispatched_at}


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
