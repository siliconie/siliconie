"""How logistics' records are shown. Money is in decimal strings."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain import entities as e
from ..domain import rules


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def carrier(c: e.Carrier) -> dict[str, Any]:
    return {"place": c.container_id, "name": c.name, "modes": c.modes, "description": c.description,
            "phone": c.phone, "public": c.public, "active": c.active}


def zone(z: e.Zone) -> dict[str, Any]:
    return {"id": z.id, "name": z.name, "regions": z.regions, "districts": z.districts, "currency": z.currency,
            "fee": money(z.fee), "per_kg": money(z.per_kg), "free_over": money(z.free_over),
            "eta_days": z.eta_days, "active": z.active}


def driver(d: e.Driver) -> dict[str, Any]:
    return {"id": d.id, "person": d.person, "name": d.name, "phone": d.phone, "mode": d.mode, "active": d.active}


def vehicle(v: e.Vehicle) -> dict[str, Any]:
    return {"id": v.id, "mode": v.mode, "plate": v.plate, "capacity_kg": money(v.capacity_kg), "active": v.active}


def step(x: e.Step, *, full: bool = True) -> dict[str, Any]:
    out = {"status": x.status, "at": x.at}
    if full:
        out.update({"note": x.note, "lat": x.lat, "lng": x.lng})
    return out


def shipment(s: e.Shipment, steps: list[e.Step] | None = None, *, code: bool = False) -> dict[str, Any]:
    """As the shop, the carrier and its driver see it. Only the recipient sees the code to give at the door."""
    out = {"id": s.id, "tracking_code": s.tracking_code, "status": s.status, "shipper": s.shipper_id,
           "carrier": s.carrier_id, "offered_to": s.offered_to, "driver": s.driver_id, "vehicle": s.vehicle_id,
           "reference": s.reference, "source_type": s.source_type or None, "origin": s.origin,
           "destination": s.destination, "recipient_name": s.recipient_name, "recipient_phone": s.recipient_phone,
           "items": s.items, "weight_grams": s.weight_grams, "value": money(s.value), "currency": s.currency,
           "fee": money(s.fee), "code_required": s.code_required, "proof": s.proof, "note": s.note,
           "created_at": s.created_at, "delivered_at": s.delivered_at}
    if steps is not None:
        out["steps"] = [step(x) for x in steps]
    if code:
        out["delivery_code"] = s.delivery_code
    return out


def tracked(s: e.Shipment, steps: list[e.Step], carrier_name: str) -> dict[str, Any]:
    """What anyone with the tracking code sees: no names, phones or streets."""
    return {"tracking_code": s.tracking_code, "status": s.status, "carrier": carrier_name or None,
            "from": rules.public_place(s.origin), "to": rules.public_place(s.destination),
            "steps": [step(x, full=False) for x in steps], "delivered_at": s.delivered_at}
