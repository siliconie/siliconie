"""Logistics' events, emitted once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("logistics.shipment.offered")
class ShipmentOffered:
    """A carrier is asked to take a shipment."""

    shipment: UUID
    carrier: UUID
    shipper: UUID
    tracking_code: str


@event("logistics.shipment.assigned")
class ShipmentAssigned:
    shipment: UUID
    carrier: UUID
    driver: UUID
    person: UUID  # the driver's account
    tracking_code: str


@event("logistics.shipment.moved")
class ShipmentMoved:
    """A shipment's status changed: picked up, on its way, delivered, failed or cancelled (and the rest)."""

    shipment: UUID
    shipper: UUID
    carrier: UUID | None
    recipient: UUID | None
    tracking_code: str
    status: str
    previous: str
    note: str
    source_type: str
    source_id: str


ALL = [ShipmentOffered, ShipmentAssigned, ShipmentMoved]
