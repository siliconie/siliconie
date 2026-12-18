"""Logistics for people (``member``): drivers see and move the shipments given to them; recipients follow what is
coming to them, with the code to give at the door."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import riders, shipments
from ..application.ports import store
from . import shapes

MEMBER = ["member"]
DRIVE = "logistics.drive"
RECEIVE = "logistics.receive"
PERMISSIONS = [DRIVE, RECEIVE]
PLACES = ("shipper", "carrier")  # the places named beside their ids in each answer


@dataclass
class ById:
    id: UUID


@query("logistics.delivery.mine", permission=DRIVE, audiences=MEMBER)
def delivery_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """Shipments given to you as a driver, not yet done."""
    drivers = [d.id for d in store().drivers.of_person(ctx.actor.id) if d.active]
    found = page_of(ctx, lambda after, limit: store().shipments.of_drivers(drivers, after, limit) if drivers else [],
                    data, shapes.shipment)
    return shapes.named(found, *PLACES)


@dataclass
class Record:
    id: UUID
    status: str  # picked_up, in_transit, delivered or failed
    note: str = ""
    code: str = ""  # the recipient's, when delivered
    received_by: str = ""
    file: str = ""
    lat: float | None = None
    lng: float | None = None
    collected: bool = False  # you took the cash, for a cash-on-delivery shipment


@command("logistics.delivery.record", permission=DRIVE, audiences=MEMBER)
def delivery_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Move a shipment given to you: picked up, on its way, delivered (with the recipient's code and who took it,
    or a picture) or failed (saying why)."""
    s = shipments.step(ctx, shipments.driving(ctx, data.id), data.status, note=data.note, code=data.code,
                       received_by=data.received_by, file=data.file or None, lat=data.lat, lng=data.lng,
                       collected=data.collected)
    found = shapes.shipment(s, full=True)
    return shapes.named(found, *PLACES)


@dataclass
class Here:
    lat: float
    lng: float
    accuracy_m: float | None = None


@command("logistics.delivery.here", permission=DRIVE, audiences=MEMBER)
def delivery_here(ctx: Context, data: Here) -> dict[str, Any]:
    """Say where you are, as a driver on the road: kept for every shipment you carry now, so the people sending
    and waiting see you coming. Send it every half minute or so while you ride."""
    return riders.share(ctx, data.lat, data.lng, data.accuracy_m)


@dataclass
class Adopt:
    tracking_code: str
    delivery_code: str


@command("logistics.parcel.add", permission=RECEIVE, audiences=MEMBER,
         limits=(Limit(10, 60, per="actor"), Limit(30, 3600, per="actor")))
def parcel_add(ctx: Context, data: Adopt) -> dict[str, Any]:
    """Add a parcel someone sent you by hand, with its tracking code and the code you were given for the door.
    It then shows in your parcels, and you hear as it moves."""
    found = shapes.shipment(shipments.adopt(ctx, data.tracking_code, data.delivery_code), code=True)
    return shapes.named(found, *PLACES)


@query("logistics.parcel.mine", permission=RECEIVE, audiences=MEMBER)
def parcel_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """What is being delivered to you, with the code to give the driver."""
    found = page_of(ctx, lambda after, limit: store().shipments.to_person(ctx.actor.id, after, limit), data,
                    lambda s: shapes.shipment(s, code=True))
    return shapes.named(found, *PLACES)


@dataclass
class Picture:
    id: UUID
    name: str
    content_type: str
    size: int


@command("logistics.delivery.picture", permission=DRIVE, audiences=MEMBER)
def delivery_picture(ctx: Context, data: Picture) -> dict[str, Any]:
    """Start uploading a picture of a delivery given to you; give its file id when you record it delivered. It
    becomes part of the carrier's numbered proof of delivery."""
    file, upload = shipments.upload_proof(ctx, shipments.driving(ctx, data.id), data.name, data.content_type,
                                          data.size)
    return {"file": file, "upload": upload}


OPERATIONS = [delivery_picture, delivery_mine, delivery_record, delivery_here, parcel_add, parcel_mine]
