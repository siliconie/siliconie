"""How tours are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import booking, touring
from ..application.ports import store
from ..domain import entities as e


def tour(t: e.Tour) -> dict[str, Any]:
    return {"id": t.id, "title": t.title, "slug": t.slug, "currency": t.currency, "adult_price": t.adult_price,
            "child_price": t.child_price, "summary": t.summary, "description": t.description,
            "category": t.category, "region": t.region, "destinations": t.destinations,
            "duration_days": t.duration_days, "difficulty": t.difficulty, "min_age": t.min_age,
            "group_max": t.group_max, "booking_mode": t.booking_mode, "inclusions": t.inclusions,
            "exclusions": t.exclusions, "itinerary": t.itinerary, "deposit_percent": t.deposit_percent,
            "balance_due_days": t.balance_due_days, "cancellation": t.cancellation, "status": t.status}


def departure(d: e.Departure, *, staff: bool = False) -> dict[str, Any]:
    t = store().tours.get(d.tour_id)
    adult, child = touring.price_of(t, d) if t else (d.price, d.price)
    out = {"id": d.id, "tour": d.tour_id, "starts_on": d.starts_on, "ends_on": d.ends_on, "seats": d.seats,
           "seats_left": touring.seats_left(d), "adult_price": adult, "child_price": child, "status": d.status}
    if staff:
        out.update({"price": d.price, "guide": d.guide_id, "vehicle": d.vehicle, "notes": d.notes})
    return out


def booked(x: e.Booking, *, staff: bool = False) -> dict[str, Any]:
    t = store().tours.get(x.tour_id)
    d = store().departures.get(x.departure_id)
    out = {"id": x.id, "reference": x.reference, "tour": x.tour_id, "tour_title": t.title if t else "",
           "departure": x.departure_id, "starts_on": d.starts_on if d else None, "adults": x.adults,
           "children": x.children, "currency": x.currency, "total": x.total, "deposit": x.deposit,
           "paid": booking.paid(x), "status": x.status, "travellers": x.travellers, "requests": x.requests,
           "policy": x.policy, "deposit_token": x.deposit_token, "balance_token": x.balance_token,
           "hold_until": x.hold_until, "decision_note": x.decision_note, "cancel_reason": x.cancel_reason,
           "refunded": x.refunded}
    if staff:
        out.update({"person": x.person_id, "contact_name": x.contact_name, "contact_phone": x.contact_phone,
                    "contact_email": x.contact_email, "deposit_invoice": x.deposit_invoice,
                    "balance_invoice": x.balance_invoice})
    return out
