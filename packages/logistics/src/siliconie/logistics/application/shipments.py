"""Shipments: made by a shop (by hand, or for a paid order through commerce), carried by the shop's own fleet,
offered to a carrier that accepts or declines, or left in the open pool for listed carriers to claim (the first
one gets it). The carrier gives it to a driver, who picks it up, takes it on its way, and delivers it with the
recipient's code and a name or picture, or says it failed. Every step is kept as a milestone in tracking, and
anyone with the tracking code can follow it."""
from __future__ import annotations

import hmac

from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, Limited, NotFound, registry

from siliconie.documents.interface import api as documents
from siliconie.geo.interface import api as geo
from siliconie.kernel.isolation import system_context
from siliconie.routing.interface import api as routing
from siliconie.settlement.interface import api as settlement
from siliconie.tracking.interface import api as tracking

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .carriers import carrier_for, quote
from .ports import SHIPMENT, as_uuid, now, refusals, store


def find(shipment_id: Any) -> e.Shipment:
    try:
        found = store().shipments.get(as_uuid(shipment_id))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="shipment_not_found")
    return found


def of_shipper(ctx: Context, shipment_id: Any) -> e.Shipment:
    found = find(shipment_id)
    if found.shipper_id != ctx.container.id:
        raise NotFound(code="shipment_not_found")
    return found


def of_carrier(ctx: Context, shipment_id: Any) -> e.Shipment:
    """A shipment this place carries, or one offered to it, or one in the open pool."""
    found = find(shipment_id)
    if ctx.container.id not in (found.carrier_id, found.offered_to) and not (
            found.carrier_id is None and found.offered_to is None and found.status == e.UNASSIGNED):
        raise NotFound(code="shipment_not_found")
    return found


def _record(ctx: Context, s: e.Shipment, status: str, note: str = "", *, lat: Any = None, lng: Any = None) -> None:
    previous, s.status, s.updated_at = s.status, status, now()
    store().shipments.save(s)
    tracking.record(ctx, SHIPMENT, s.id, status, note=note, lat=lat, lng=lng, at=s.updated_at)
    ctx.emit(ev.ShipmentMoved(shipment=s.id, shipper=s.shipper_id, carrier=s.carrier_id, recipient=s.recipient,
                              tracking_code=s.tracking_code, status=status, previous=previous, note=note,
                              source_type=s.source_type, source_id=s.source_id))


def _offer(ctx: Context, s: e.Shipment, carrier: UUID | None) -> None:
    """To the shop's own fleet, to a carrier to accept, or (with nobody) the open pool."""
    if carrier == s.shipper_id:
        s.carrier_id, s.offered_to = carrier, None
        _record(ctx, s, e.UNASSIGNED, "Kept by the shop's own riders")
    elif carrier is not None:
        s.carrier_id, s.offered_to = None, carrier
        _record(ctx, s, e.OFFERED)
        ctx.emit(ev.ShipmentOffered(shipment=s.id, carrier=carrier, shipper=s.shipper_id,
                                    tracking_code=s.tracking_code))
    else:
        s.carrier_id, s.offered_to = None, None
        _record(ctx, s, e.UNASSIGNED, "Open for carriers to claim")


def send(ctx: Context, given: dict[str, Any], *, source_type: str = "", source_id: str = "") -> e.Shipment:
    """A shop sends goods: to its carrier (``logistics.carrier``, or its own riders), or a carrier it names, or
    the open pool (``"carrier": "pool"``)."""
    s = store()
    place = ctx.container.id
    with refusals():
        ship = e.Shipment(
            id=uuid4(), tracking_code=rules.tracking_code(), shipper_id=place, source_type=source_type,
            source_id=source_id, reference=rules.text(given.get("reference"), "reference", 60),
            origin=geo.address(given.get("origin"), "origin", required=False),
            destination=geo.address(given.get("destination"), "destination"),
            recipient_name=rules.text(given.get("recipient_name"), "recipient_name", 120),
            recipient_phone=rules.text(given.get("recipient_phone"), "recipient_phone", 30, required=True),
            currency=rules.text(given.get("currency"), "currency", 3).upper(),
            fee=rules.money(given.get("fee") or 0, "fee"), value=rules.money(given.get("value") or 0, "value"),
            collect=rules.money(given.get("collect") or 0, "collect"),
            note=rules.text(given.get("note"), "note", 500), created_at=now())
    if given.get("recipient"):
        ship.recipient = as_uuid(given["recipient"])
    items = given.get("items") or []
    if not isinstance(items, list) or len(items) > 100:
        raise Invalid(fields={"items": "invalid"})
    with refusals():
        ship.items = [{"title": rules.text(x.get("title"), "items.title", 300, required=True),
                       "quantity": str(x.get("quantity") or "1")} for x in items if isinstance(x, dict)]
    weight = given.get("weight_grams") or 0
    if isinstance(weight, bool) or not isinstance(weight, int) or not 0 <= weight <= 10**8:
        raise Invalid(fields={"weight_grams": "invalid"})
    ship.weight_grams = weight
    ship.code_required = bool(given.get("code_required", True))
    code = str(given.get("delivery_code") or "").strip()
    ship.delivery_code = code[:10] if code else rules.delivery_code()
    if not ship.origin:
        from siliconie.container.interface import api as containers

        there = containers.containers_of([place]).get(place)
        name = (there.display_name or there.name) if there else ""
        kept = ctx.settings("logistics.send_from") or {}
        ship.origin = {**kept, "label": kept.get("label") or name} if kept else {"label": name}
    chosen = given.get("carrier")
    if chosen == "pool":
        carrier = None
    elif chosen:
        carrier = as_uuid(chosen)
        found = s.carriers.get(carrier)
        if carrier != place and (found is None or not found.public or not found.active):
            raise NotFound(code="carrier_not_found")
    else:
        carrier = carrier_for(place)
    asked = given.get("extras") or []
    if not isinstance(asked, list) or len(asked) > 10:
        raise Invalid(fields={"extras": "invalid"})
    if not ship.fee and carrier is not None:
        priced = quote(place, ship.destination, ship.weight_grams, ship.value, ship.currency, asked)
        ship.fee = priced["fee"] if priced else e.ZERO
        ship.extras = priced["chosen"] if priced else []
    elif asked:
        with refusals():
            ship.extras = [rules.text(a, "extras", 60, required=True) for a in asked]
    s.shipments.add(ship)
    _offer(ctx, ship, carrier)
    return ship


def offer(ctx: Context, shipment_id: Any, carrier: Any) -> e.Shipment:
    """The shop offers a shipment nobody took to a carrier, its own riders, or the open pool (``"pool"``)."""
    s = of_shipper(ctx, shipment_id)
    if s.status not in (e.UNASSIGNED, e.OFFERED, e.FAILED) or (s.carrier_id and s.carrier_id != s.shipper_id
                                                               and s.status != e.FAILED):
        raise Conflict(code="shipment_taken")
    if carrier == "pool":
        target = None
    else:
        target = as_uuid(carrier)
        found = store().carriers.get(target)
        if target != ctx.container.id and (found is None or not found.public or not found.active):
            raise NotFound(code="carrier_not_found")
    s.driver_id = None
    _offer(ctx, s, target)
    return s


def accept(ctx: Context, shipment_id: Any) -> e.Shipment:
    s = store().shipments.locked(find(shipment_id).id)
    if s.status != e.OFFERED or s.offered_to != ctx.container.id:
        raise Conflict(code="shipment_not_offered")
    s.carrier_id, s.offered_to = ctx.container.id, None
    _record(ctx, s, e.UNASSIGNED, "Accepted by the carrier")
    return s


def decline(ctx: Context, shipment_id: Any, reason: str = "") -> e.Shipment:
    """The carrier says no: the shipment goes to the open pool, and the shop may offer it elsewhere."""
    s = store().shipments.locked(find(shipment_id).id)
    if s.status != e.OFFERED or s.offered_to != ctx.container.id:
        raise Conflict(code="shipment_not_offered")
    with refusals():
        reason = rules.text(reason, "reason", 300)
    s.offered_to = None
    _record(ctx, s, e.UNASSIGNED, reason or "Declined by the carrier")
    return s


def claim(ctx: Context, shipment_id: Any) -> e.Shipment:
    """A listed carrier takes a shipment from the open pool. The first to claim it gets it."""
    found = store().carriers.get(ctx.container.id)
    if found is None or not found.public or not found.active:
        raise Forbidden(code="carrier_not_listed")
    s = find(shipment_id)
    if not store().shipments.claim(s.id, ctx.container.id):
        raise Conflict(code="shipment_taken")
    s = find(s.id)
    _record(ctx, s, e.UNASSIGNED, "Claimed by the carrier")
    return s


def assign(ctx: Context, shipment_id: Any, driver_id: Any, vehicle_id: Any = None) -> e.Shipment:
    """The carrier gives a shipment to one of its drivers (or another one, before it is picked up)."""
    from .carriers import find_driver

    s = store().shipments.locked(find(shipment_id).id)
    if s.carrier_id != ctx.container.id:
        raise NotFound(code="shipment_not_found")
    if s.status not in (e.UNASSIGNED, e.ASSIGNED, e.FAILED):
        raise Conflict(code="shipment_left")
    driver = find_driver(ctx, driver_id)
    if not driver.active:
        raise Conflict(code="driver_not_active")
    s.driver_id = driver.id
    if vehicle_id:
        v = store().vehicles.get(as_uuid(vehicle_id))
        if v is None or v.container_id != ctx.container.id:
            raise NotFound(code="vehicle_not_found")
        s.vehicle_id = v.id
    _record(ctx, s, e.ASSIGNED, f"Given to {driver.name}")
    ctx.emit(ev.ShipmentAssigned(shipment=s.id, carrier=ctx.container.id, driver=driver.id, person=driver.person,
                                 tracking_code=s.tracking_code))
    return s


def driving(ctx: Context, shipment_id: Any) -> e.Shipment:
    """A shipment given to the person calling, as one of the carrier's drivers."""
    s = find(shipment_id)
    driver = store().drivers.get(s.driver_id) if s.driver_id else None
    if driver is None or driver.person != ctx.actor.id or not driver.active:
        raise NotFound(code="shipment_not_found")
    return s


def step(ctx: Context, s: e.Shipment, status: str, *, note: str = "", code: str = "", received_by: str = "",
         file: Any = None, lat: Any = None, lng: Any = None, collected: bool = False) -> e.Shipment:
    """The driver (or the carrier's dispatcher) moves a shipment on: picked up, in transit, delivered (with the
    recipient's code, and who took it or a picture) or failed (saying why)."""
    s = store().shipments.locked(s.id)
    with refusals():
        status = rules.move(s.status, status)
        note = rules.text(note, "note", 300, required=status == e.FAILED)
        if status == e.DELIVERED:
            received_by = rules.text(received_by, "received_by", 120)
            rules.check_proof(s, code, received_by, file, collected)
    geo.point(lat, lng)  # checked before anything is kept
    if status == e.DELIVERED:
        s.proof = _proof(ctx, s, received_by, file, lat, lng)
        s.delivered_at = now()
    _record(ctx, s, status, note, lat=lat, lng=lng)
    _settle(ctx, s, status, note)
    if status == e.DELIVERED:
        _owe(s)
    return s


COD, FEE, CLAIM = "logistics.cash_on_delivery", "logistics.delivery_fee", "logistics.claim"


def _owe(s: e.Shipment) -> None:
    """A carrier delivering for a shop owes it the cash it collected; the shop owes the carrier its fee
    (settlement nets them off). A shop delivering itself owes nobody."""
    if not s.carrier_id or s.carrier_id == s.shipper_id:
        return
    currency = s.currency or "TZS"
    if s.collect:
        settlement.owe(s.carrier_id, s.shipper_id, s.collect, currency, COD, source_type=SHIPMENT, source_id=s.id,
                       memo=f"Cash collected for {s.tracking_code}")
    if s.fee:
        settlement.owe(s.shipper_id, s.carrier_id, s.fee, currency, FEE, source_type=SHIPMENT, source_id=s.id,
                       memo=f"Delivering {s.tracking_code}")


def _proof(ctx: Context, s: e.Shipment, received_by: str, file: Any, lat: Any, lng: Any) -> dict[str, Any]:
    """The carrier's numbered proof of delivery (documents), with the picture when one was taken."""
    data = {"tracking_code": s.tracking_code, "received_by": received_by, "code_checked": s.code_required,
            "collected": str(s.collect) if s.collect else None,
            "recorded_by": str(ctx.actor.id) if ctx.actor else "", "reference": s.reference,
            **({"lat": lat, "lng": lng} if lat is not None and lng is not None else {})}
    with system_context(s.carrier_id) as there:
        pod = documents.issue(there, documents.PROOF_OF_DELIVERY, subject_type=SHIPMENT, subject_id=s.id,
                              title=f"Delivery {s.tracking_code}", data=data, files=[file] if file else [])
    return {"received_by": received_by, "document": str(pod["id"]), "number": pod["number"],
            **({"file": str(file)} if file else {})}


_STOPS = {e.PICKED_UP: (routing.PICKUP, routing.DONE), e.DELIVERED: (routing.DROPOFF, routing.DONE),
          e.FAILED: (routing.DROPOFF, routing.SKIPPED), e.CANCELLED: (routing.DROPOFF, routing.SKIPPED)}


def _settle(ctx: Context, s: e.Shipment, status: str, note: str) -> None:
    """Move on the stops for this shipment on its carrier's trips (routing)."""
    if s.carrier_id and status in _STOPS:
        kind, moved = _STOPS[status]
        routing.settle(ctx, s.carrier_id, SHIPMENT, s.id, kind, moved, note or status)


def upload_proof(ctx: Context, s: e.Shipment, name: str, content_type: str, size: int
                 ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start uploading a picture of the delivery, kept by the carrier; give its id when recording delivered."""
    if s.status not in e.LIVE:
        raise Conflict(code="shipment_not_with_driver")
    with system_context(s.carrier_id) as there:
        return documents.upload(there, name, content_type, size, person=ctx.actor.id if ctx.actor else None)


def cancel(ctx: Context, s: e.Shipment, reason: str) -> e.Shipment:
    """The shop calls a shipment off, before it is picked up."""
    s = store().shipments.locked(s.id)
    if not rules.can_cancel(s.status):
        raise Conflict(code="shipment_left")
    with refusals():
        reason = rules.text(reason, "reason", 300, required=True)
    s.offered_to = None
    _record(ctx, s, e.CANCELLED, reason)
    _settle(ctx, s, e.CANCELLED, reason)
    return s


def adopt(ctx: Context, tracking_code: str, delivery_code: str) -> e.Shipment:
    """Someone given a parcel's tracking code and its code for the door adds it to their parcels: for a shipment
    sent by hand, which names no account. Both codes must match, so nobody adds a parcel they were not told about;
    a parcel already someone else's is not theirs to take."""
    found = store().shipments.by_code(str(tracking_code or "").strip().upper()[:12])
    given = str(delivery_code or "").strip()
    if found is not None and not registry.one("kernel.rate_limiter").hit(
            f"logistics.parcel.add|{found.id}", rules.ADOPT_TRIES, rules.ADOPT_WINDOW):
        raise Limited()  # counted outside the transaction: whoever tries, a door code cannot be guessed
    if found is None or not given or not hmac.compare_digest(given, found.delivery_code):
        raise NotFound(code="parcel_codes_wrong")
    if found.recipient == ctx.actor.id:
        return found
    if found.recipient is not None:
        raise NotFound(code="parcel_codes_wrong")
    s = store()
    locked = s.shipments.locked(found.id)
    if locked is None or locked.recipient is not None:
        raise NotFound(code="parcel_codes_wrong")
    locked.recipient = ctx.actor.id
    s.shipments.save(locked)
    return locked


def track(code: str) -> e.Shipment:
    found = store().shipments.by_code(str(code or "").strip().upper()[:12])
    if found is None:
        raise NotFound(code="shipment_not_found")
    return found
