"""Logistics for people (``member``): drivers see and move the shipments given to them; recipients follow what is
coming to them, with the code to give at the door."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import shipments
from ..application.ports import store
from . import shapes

MEMBER = ["member"]
DRIVE = "logistics.drive"
RECEIVE = "logistics.receive"
PERMISSIONS = [DRIVE, RECEIVE]


@dataclass
class ById:
    id: UUID


@query("logistics.delivery.mine", permission=DRIVE, audiences=MEMBER)
def delivery_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """Shipments given to you as a driver, not yet done."""
    drivers = [d.id for d in store().drivers.of_person(ctx.actor.id) if d.active]
    return page_of(ctx, lambda after, limit: store().shipments.of_drivers(drivers, after, limit) if drivers else [],
                   data, shapes.shipment)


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


@command("logistics.delivery.record", permission=DRIVE, audiences=MEMBER)
def delivery_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Move a shipment given to you: picked up, on its way, delivered (with the recipient's code and who took it,
    or a picture) or failed (saying why)."""
    s = shipments.step(ctx, shipments.driving(ctx, data.id), data.status, note=data.note, code=data.code,
                       received_by=data.received_by, file=data.file or None, lat=data.lat, lng=data.lng)
    return shapes.shipment(s, store().steps.of(s.id))


@query("logistics.parcel.mine", permission=RECEIVE, audiences=MEMBER)
def parcel_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """What is being delivered to you, with the code to give the driver."""
    return page_of(ctx, lambda after, limit: store().shipments.to_person(ctx.actor.id, after, limit), data,
                   lambda s: shapes.shipment(s, code=True))


OPERATIONS = [delivery_mine, delivery_record, parcel_mine]
