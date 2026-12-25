"""How bookings are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application.ports import store
from ..domain import entities as e
from ..domain import rules


def service(s: e.Service) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "summary": s.summary, "minutes": s.minutes,
            "buffer_minutes": s.buffer_minutes, "capacity": s.capacity, "price": s.price, "deposit": s.deposit,
            "currency": s.currency, "needs_approval": s.needs_approval, "open_to": s.open_to,
            "lead_minutes": s.lead_minutes, "horizon_days": s.horizon_days, "cancel_hours": s.cancel_hours,
            "resources": s.resources, "status": s.status}


def offered(s: e.Service) -> dict[str, Any]:
    """A service as people booking it see it."""
    names = [r.name for raw in s.resources if (r := store().resources.get(raw)) and r.status == e.ACTIVE]
    return {"id": s.id, "name": s.name, "summary": s.summary, "minutes": s.minutes, "capacity": s.capacity,
            "price": s.price, "deposit": s.deposit, "currency": s.currency, "needs_approval": s.needs_approval,
            "cancel_hours": s.cancel_hours, "resources": names}


def resource(r: e.Resource) -> dict[str, Any]:
    return {"id": r.id, "name": r.name, "kind": r.kind, "person": r.person_id, "time_zone": r.time_zone,
            "hours": r.hours, "status": r.status}


def block(b: e.Block) -> dict[str, Any]:
    return {"id": b.id, "resource": b.resource_id, "starts_at": b.starts_at, "ends_at": b.ends_at,
            "reason": b.reason}


def booking(b: e.Booking, *, staff: bool = False) -> dict[str, Any]:
    s, r = store().services.get(b.service_id), store().resources.get(b.resource_id)
    out = {"id": b.id, "service": b.service_id, "service_name": s.name if s else "", "resource": b.resource_id,
           "resource_name": r.name if r else "", "starts_at": b.starts_at, "ends_at": b.ends_at,
           "local": rules.local(b.starts_at, r.time_zone) if r else "", "seats": b.seats, "status": b.status,
           "amount": b.amount, "currency": b.currency, "paid": b.paid}
    if staff:
        out.update({"person": b.person_id, "name": b.name, "phone": b.phone, "payment": b.payment_id,
                    "note": b.note, "created_at": b.created_at})
    return out
