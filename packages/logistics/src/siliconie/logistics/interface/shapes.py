"""How logistics' records are shown. Money is in decimal strings."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from siliconie.geo.interface import api as geo
from siliconie.tracking.interface import api as tracking

from ..application.ports import SHIPMENT
from ..domain import entities as e


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def carrier(c: e.Carrier) -> dict[str, Any]:
    return {"place": c.container_id, "name": c.name, "modes": c.modes, "description": c.description,
            "phone": c.phone, "public": c.public, "active": c.active}


def zone(z: e.Zone) -> dict[str, Any]:
    return {"id": z.id, "name": z.name, "regions": z.regions, "districts": z.districts, "currency": z.currency,
            "fee": money(z.fee), "per_kg": money(z.per_kg), "free_over": money(z.free_over),
            "eta_days": z.eta_days, "active": z.active, "surcharges": z.surcharges}


def driver(d: e.Driver) -> dict[str, Any]:
    return {"id": d.id, "person": d.person, "name": d.name, "phone": d.phone, "mode": d.mode, "active": d.active}


def vehicle(v: e.Vehicle) -> dict[str, Any]:
    return {"id": v.id, "mode": v.mode, "plate": v.plate, "capacity_kg": money(v.capacity_kg), "active": v.active}


def steps(s: e.Shipment, *, full: bool = True) -> list[dict[str, Any]]:
    """Its steps from tracking, oldest first. ``full`` adds the note and where it was."""
    out = []
    for x in tracking.history(SHIPMENT, s.id, full=full):
        step = {"status": x["code"], "at": x["at"]}
        if full:
            step.update({"note": x["note"], "lat": x["lat"], "lng": x["lng"]})
        out.append(step)
    return out


def shipment(s: e.Shipment, *, full: bool = False, code: bool = False) -> dict[str, Any]:
    """As the shop, the carrier and its driver see it; ``full`` adds its steps and where its driver last said it
    was, while it is with them. Only the recipient sees the code to give at the door."""
    out = {"id": s.id, "tracking_code": s.tracking_code, "status": s.status, "shipper": s.shipper_id,
           "carrier": s.carrier_id, "offered_to": s.offered_to, "driver": s.driver_id, "vehicle": s.vehicle_id,
           "reference": s.reference, "source_type": s.source_type or None, "origin": s.origin,
           "destination": s.destination, "recipient_name": s.recipient_name, "recipient_phone": s.recipient_phone,
           "items": s.items, "weight_grams": s.weight_grams, "value": money(s.value), "currency": s.currency,
           "fee": money(s.fee), "collect": money(s.collect), "extras": s.extras,
           "code_required": s.code_required, "proof": s.proof, "note": s.note,
           "created_at": s.created_at, "delivered_at": s.delivered_at}
    if full:
        out["steps"] = steps(s)
        out["position"] = tracking.position(SHIPMENT, s.id) if s.status in e.LIVE else None
    if code:
        out["delivery_code"] = s.delivery_code
    return out


def tracked(s: e.Shipment, carrier_name: str) -> dict[str, Any]:
    """What anyone with the tracking code sees: no names, phones, streets or positions."""
    return {"tracking_code": s.tracking_code, "status": s.status, "carrier": carrier_name or None,
            "from": geo.public(s.origin), "to": geo.public(s.destination),
            "steps": steps(s, full=False), "delivered_at": s.delivered_at}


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
