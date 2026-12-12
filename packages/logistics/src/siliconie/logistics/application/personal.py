"""A person's data in logistics: what was delivered to them, and their work as a driver. Shipments stay with the
places that sent and carried them, without the person's name, phone or street."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {
        "deliveries": [{"tracking_code": x.tracking_code, "status": x.status, "destination": x.destination,
                        "recipient_name": x.recipient_name, "recipient_phone": x.recipient_phone,
                        "created_at": x.created_at.isoformat() if x.created_at else None}
                       for x in s.shipments.all_to(person)],
        "driving": [{"place": str(d.container_id), "name": d.name, "phone": d.phone, "mode": d.mode,
                     "active": d.active} for d in s.drivers.of_person(person)],
    }


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    count = 0
    for x in s.shipments.all_to(person):
        x.recipient_name, x.recipient_phone = "", ""
        x.destination = {k: v for k, v in x.destination.items() if k in ("region", "district", "country")}
        s.shipments.save(x)
        count += 1
    for d in s.drivers.of_person(person):
        d.name, d.phone, d.active = "Former driver", "", False
        s.drivers.save(d)
        count += 1
    return count
