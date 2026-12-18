"""Logistics for a place's staff (``manage``): as a shop sending goods, and as a carrier with zones, drivers and
vehicles that takes, claims and assigns shipments."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, Page, command, page_of, query

from ..application import carriers, riders, rounds, shipments
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
SHIP = "logistics.ship"  # send goods and follow them
DISPATCH = "logistics.dispatch"  # run the place's deliveries as a carrier
PERMISSIONS = [SHIP, DISPATCH]
PLACES = ("shipper", "carrier")  # the places named beside their ids in each answer


@dataclass
class ById:
    id: UUID


def _full(s) -> dict[str, Any]:
    found = shapes.shipment(s, full=True)
    return shapes.named(found, *PLACES)


# As a shop.

@dataclass
class Send:
    destination: dict[str, Any]
    recipient_phone: str
    recipient_name: str = ""
    recipient: UUID | None = None
    items: list[dict[str, Any]] = field(default_factory=list)
    weight_grams: int = 0
    value: str = "0"
    currency: str = ""
    fee: str = ""
    collect: str = ""  # cash the driver takes from the recipient for the shop
    reference: str = ""
    note: str = ""
    origin: dict[str, Any] = field(default_factory=dict)
    carrier: str = ""  # a listed carrier's place, "pool", or empty for the place's own carrier
    code_required: bool = True
    extras: list[str] = field(default_factory=list)  # the carrier's extras wanted, such as "Fragile"


@command("logistics.shipment.send", permission=SHIP, audiences=MANAGE)
def shipment_send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send goods to someone. Give the recipient their code (``delivery_code`` in the answer) to show the driver."""
    given = {k: v for k, v in data.__dict__.items() if v not in (None, "")}
    if data.recipient:
        given["recipient"] = data.recipient
    s = shipments.send(ctx, given)
    return {**_full(s), "delivery_code": s.delivery_code}


@dataclass
class ShipmentFilter(Page):
    status: str = ""


@query("logistics.shipment.sent", permission=SHIP, audiences=MANAGE)
def shipment_sent(ctx: Context, data: ShipmentFilter) -> dict[str, Any]:
    """What the place sent, by status."""
    found = page_of(ctx, lambda after, limit: store().shipments.sent_by(ctx.container.id, after, limit,
                                                                        data.status), data, shapes.shipment)
    return shapes.named(found, *PLACES)


@query("logistics.shipment.show", permission=SHIP, audiences=MANAGE)
def shipment_show(ctx: Context, data: ById) -> dict[str, Any]:
    """A shipment the place sent or carries, with every step."""
    s = shipments.find(data.id)
    if ctx.container.id not in (s.shipper_id, s.carrier_id, s.offered_to):
        s = shipments.of_carrier(ctx, data.id)
    return _full(s)


@dataclass
class Offer:
    id: UUID
    carrier: str  # a listed carrier's place, the place itself, or "pool"


@command("logistics.shipment.offer", permission=SHIP, audiences=MANAGE)
def shipment_offer(ctx: Context, data: Offer) -> dict[str, Any]:
    """Offer a shipment nobody took to another carrier, the place's own riders, or the open pool."""
    return _full(shipments.offer(ctx, data.id, data.carrier))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("logistics.shipment.cancel", permission=SHIP, audiences=MANAGE)
def shipment_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """Call a shipment off before it is picked up."""
    return _full(shipments.cancel(ctx, shipments.of_shipper(ctx, data.id), data.reason))


# As a carrier.

@query("logistics.carrier.show", permission=DISPATCH, audiences=MANAGE)
def carrier_show(ctx: Context, data: Page) -> dict[str, Any]:
    """The place's delivery profile, zones, drivers and vehicles."""
    s = store()
    found = carriers.profile(ctx.container.id)
    return {"carrier": shapes.carrier(found) if found else None,
            "zones": [shapes.zone(z) for z in s.zones.of(ctx.container.id)],
            "drivers": [shapes.driver(d) for d in s.drivers.of(ctx.container.id)],
            "vehicles": [shapes.vehicle(v) for v in s.vehicles.of(ctx.container.id)]}


@dataclass
class Profile:
    name: str | None = None
    modes: list[str] | None = None
    description: str | None = None
    phone: str | None = None
    public: bool | None = None  # listed for shops, and may claim from the open pool
    active: bool | None = None


@command("logistics.carrier.update", permission=DISPATCH, audiences=MANAGE)
def carrier_update(ctx: Context, data: Profile) -> dict[str, Any]:
    return shapes.carrier(carriers.update(ctx, {k: v for k, v in data.__dict__.items() if v is not None}))


@dataclass
class ZoneInput:
    name: str
    regions: list[str]
    districts: list[str] = field(default_factory=list)
    currency: str = "TZS"
    fee: str = "0"
    per_kg: str = "0"
    free_over: str = ""
    eta_days: int | None = None
    surcharges: list[dict[str, Any]] = field(default_factory=list)  # [{"label", "amount"|"percent", "optional"}]


@command("logistics.zone.create", permission=DISPATCH, audiences=MANAGE)
def zone_create(ctx: Context, data: ZoneInput) -> dict[str, Any]:
    """Somewhere the place delivers: regions (and, if only some, their districts), the fee, a rate for each
    kilogram begun, and from what order value it is free."""
    return shapes.zone(carriers.add_zone(ctx, dict(data.__dict__)))


@dataclass
class ZoneChange:
    id: UUID
    name: str | None = None
    regions: list[str] | None = None
    districts: list[str] | None = None
    currency: str | None = None
    fee: str | None = None
    per_kg: str | None = None
    free_over: str | None = None
    eta_days: int | None = None
    active: bool | None = None
    surcharges: list[dict[str, Any]] | None = None


@command("logistics.zone.update", permission=DISPATCH, audiences=MANAGE)
def zone_update(ctx: Context, data: ZoneChange) -> dict[str, Any]:
    given = {k: v for k, v in data.__dict__.items() if v is not None and k != "id"}
    return shapes.zone(carriers.change_zone(ctx, data.id, given))


@command("logistics.zone.remove", permission=DISPATCH, audiences=MANAGE)
def zone_remove(ctx: Context, data: ById) -> dict[str, Any]:
    carriers.remove_zone(ctx, data.id)
    return {"removed": True}


@dataclass
class DriverInput:
    person: UUID
    name: str = ""
    phone: str = ""
    mode: str = "motorcycle"


@command("logistics.driver.create", permission=DISPATCH, audiences=MANAGE)
def driver_create(ctx: Context, data: DriverInput) -> dict[str, Any]:
    """Make one of the place's members a driver."""
    return shapes.driver(carriers.add_driver(ctx, data.person, data.name, data.phone, data.mode))


@dataclass
class DriverChange:
    id: UUID
    name: str | None = None
    phone: str | None = None
    mode: str | None = None
    active: bool | None = None


@command("logistics.driver.update", permission=DISPATCH, audiences=MANAGE)
def driver_update(ctx: Context, data: DriverChange) -> dict[str, Any]:
    given = {k: v for k, v in data.__dict__.items() if v is not None and k != "id"}
    return shapes.driver(carriers.change_driver(ctx, data.id, given))


@dataclass
class VehicleInput:
    mode: str
    plate: str = ""
    capacity_kg: str = ""


@command("logistics.vehicle.create", permission=DISPATCH, audiences=MANAGE)
def vehicle_create(ctx: Context, data: VehicleInput) -> dict[str, Any]:
    return shapes.vehicle(carriers.add_vehicle(ctx, dict(data.__dict__)))


@dataclass
class VehicleChange:
    id: UUID
    mode: str | None = None
    plate: str | None = None
    capacity_kg: str | None = None
    active: bool | None = None


@command("logistics.vehicle.update", permission=DISPATCH, audiences=MANAGE)
def vehicle_update(ctx: Context, data: VehicleChange) -> dict[str, Any]:
    given = {k: v for k, v in data.__dict__.items() if v is not None and k != "id"}
    return shapes.vehicle(carriers.change_vehicle(ctx, data.id, given))


@query("logistics.shipment.carried", permission=DISPATCH, audiences=MANAGE)
def shipment_carried(ctx: Context, data: ShipmentFilter) -> dict[str, Any]:
    """What the place carries, by status."""
    found = page_of(ctx, lambda after, limit: store().shipments.carried_by(ctx.container.id, after, limit,
                                                                           data.status), data, shapes.shipment)
    return shapes.named(found, *PLACES)


@query("logistics.rider.where", permission=DISPATCH, audiences=MANAGE)
def rider_where(ctx: Context, data: Page) -> dict[str, Any]:
    """The place's riders carrying something now, each with where they were last seen (``position``, None until
    they share it): for a live map, asked again every few seconds."""
    return {"items": riders.where(ctx.container.id)}


@query("logistics.shipment.offered", permission=DISPATCH, audiences=MANAGE)
def shipment_offered(ctx: Context, data: Page) -> dict[str, Any]:
    """Shipments shops asked the place to take."""
    found = page_of(ctx, lambda after, limit: store().shipments.offered_to(ctx.container.id, after, limit), data,
                    shapes.shipment)
    return shapes.named(found, *PLACES)


@query("logistics.shipment.pool", permission=DISPATCH, audiences=MANAGE)
def shipment_pool(ctx: Context, data: Page) -> dict[str, Any]:
    """Shipments nobody carries yet, for listed carriers to claim."""
    found = page_of(ctx, lambda after, limit: store().shipments.pool(after, limit), data, shapes.shipment)
    return shapes.named(found, *PLACES)


@command("logistics.shipment.accept", permission=DISPATCH, audiences=MANAGE)
def shipment_accept(ctx: Context, data: ById) -> dict[str, Any]:
    return _full(shipments.accept(ctx, data.id))


@dataclass
class Decline:
    id: UUID
    reason: str = ""


@command("logistics.shipment.decline", permission=DISPATCH, audiences=MANAGE)
def shipment_decline(ctx: Context, data: Decline) -> dict[str, Any]:
    """Say no: the shipment goes to the open pool."""
    return _full(shipments.decline(ctx, data.id, data.reason))


@command("logistics.shipment.claim", permission=DISPATCH, audiences=MANAGE)
def shipment_claim(ctx: Context, data: ById) -> dict[str, Any]:
    """Take a shipment from the open pool; the first carrier to claim it gets it."""
    return _full(shipments.claim(ctx, data.id))


@dataclass
class Assign:
    id: UUID
    driver: UUID
    vehicle: UUID | None = None


@command("logistics.shipment.assign", permission=DISPATCH, audiences=MANAGE)
def shipment_assign(ctx: Context, data: Assign) -> dict[str, Any]:
    """Give a shipment to one of the place's drivers."""
    return _full(shipments.assign(ctx, data.id, data.driver, data.vehicle))


@dataclass
class Record:
    id: UUID
    status: str  # picked_up, in_transit, delivered or failed
    note: str = ""
    code: str = ""  # the recipient's, when delivered
    received_by: str = ""
    file: str = ""  # a picture of the delivery, uploaded through storage
    lat: float | None = None
    lng: float | None = None
    collected: bool = False  # the cash was taken, for a cash-on-delivery shipment


def _step(ctx: Context, s, data: Record):
    return shipments.step(ctx, s, data.status, note=data.note, code=data.code, received_by=data.received_by,
                          file=data.file or None, lat=data.lat, lng=data.lng, collected=data.collected)


@command("logistics.shipment.record", permission=DISPATCH, audiences=MANAGE)
def shipment_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Record a step for one of the place's drivers."""
    s = shipments.find(data.id)
    if s.carrier_id != ctx.container.id:
        raise NotFound(code="shipment_not_found")
    return _full(_step(ctx, s, data))


@dataclass
class Round:
    driver: UUID
    shipments: list[UUID]
    vehicle: UUID | None = None
    name: str = ""
    optimise: bool = True


@command("logistics.trip.plan", permission=DISPATCH, audiences=MANAGE)
def trip_plan(ctx: Context, data: Round) -> dict[str, Any]:
    """Give several shipments to one driver and plan their trip: pick-ups first, then each drop-off nearest the one
    before. The trip is routing's (``routing.trip.show``); its stops move on as the shipments do."""
    return rounds.plan(ctx, data.driver, data.shipments, vehicle=data.vehicle, name=data.name,
                       optimise=data.optimise)


@dataclass
class Picture:
    id: UUID
    name: str
    content_type: str
    size: int


@command("logistics.shipment.picture", permission=DISPATCH, audiences=MANAGE)
def shipment_picture(ctx: Context, data: Picture) -> dict[str, Any]:
    """Start uploading a picture of a delivery by one of the place's drivers; give its file id when recording
    delivered."""
    s = shipments.find(data.id)
    if s.carrier_id != ctx.container.id:
        raise NotFound(code="shipment_not_found")
    file, upload = shipments.upload_proof(ctx, s, data.name, data.content_type, data.size)
    return {"file": file, "upload": upload}


OPERATIONS = [trip_plan, shipment_picture, shipment_send, shipment_sent, shipment_show, shipment_offer,
              shipment_cancel, carrier_show, carrier_update, zone_create, zone_update, zone_remove, driver_create,
              driver_update, vehicle_create, vehicle_update, shipment_carried, shipment_offered, shipment_pool,
              shipment_accept, shipment_decline, shipment_claim, shipment_assign, shipment_record, rider_where]
