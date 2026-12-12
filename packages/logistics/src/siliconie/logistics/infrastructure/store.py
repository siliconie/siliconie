"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item, key: str = "id") -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != key}


def _after(rows, after: str | None, limit: int):
    if after:
        rows = rows.filter(id__gt=after)
    return rows.order_by("id")[:limit]


class _Simple:
    model: Any
    entity: Any

    def add(self, item) -> None:
        self.model.objects.create(id=item.id, **_values(item))

    def save(self, item) -> None:
        self.model.objects.filter(id=item.id).update(**_values(item))

    def get(self, item_id: UUID):
        row = self.model.objects.filter(id=item_id).first()
        return _record(self.entity, row) if row else None

    def _all(self, rows) -> list:
        return [_record(self.entity, r) for r in rows]


class Carriers:
    def get(self, container_id: UUID) -> e.Carrier | None:
        row = m.Carrier.objects.filter(container_id=container_id).first()
        return _record(e.Carrier, row) if row else None

    def save(self, item: e.Carrier) -> None:
        m.Carrier.objects.update_or_create(container_id=item.container_id,
                                           defaults=_values(item, "container_id"))

    def public(self, after: str | None, limit: int) -> list[e.Carrier]:
        rows = m.Carrier.objects.filter(public=True, active=True)
        if after:
            rows = rows.filter(container_id__gt=after)
        return [_record(e.Carrier, r) for r in rows.order_by("container_id")[:limit]]


class Zones(_Simple):
    model, entity = m.Zone, e.Zone

    def delete(self, zone_id: UUID) -> None:
        m.Zone.objects.filter(id=zone_id).delete()

    def of(self, container_id: UUID) -> list[e.Zone]:
        return self._all(m.Zone.objects.filter(container_id=container_id).order_by("name", "id"))


class Drivers(_Simple):
    model, entity = m.Driver, e.Driver

    def of(self, container_id: UUID) -> list[e.Driver]:
        return self._all(m.Driver.objects.filter(container_id=container_id).order_by("name", "id"))

    def of_person(self, person: UUID) -> list[e.Driver]:
        return self._all(m.Driver.objects.filter(person=person))


class Vehicles(_Simple):
    model, entity = m.Vehicle, e.Vehicle

    def of(self, container_id: UUID) -> list[e.Vehicle]:
        return self._all(m.Vehicle.objects.filter(container_id=container_id).order_by("plate", "id"))


class Shipments(_Simple):
    model, entity = m.Shipment, e.Shipment

    def locked(self, shipment_id: UUID) -> e.Shipment | None:
        row = m.Shipment.objects.select_for_update().filter(id=shipment_id).first()
        return _record(e.Shipment, row) if row else None

    def by_code(self, code: str) -> e.Shipment | None:
        row = m.Shipment.objects.filter(tracking_code=code).first()
        return _record(e.Shipment, row) if row else None

    def claim(self, shipment_id: UUID, carrier_id: UUID) -> bool:
        return m.Shipment.objects.filter(id=shipment_id, status=e.UNASSIGNED, carrier_id__isnull=True,
                                         offered_to__isnull=True).update(carrier_id=carrier_id) == 1

    def _status(self, rows, status: str):
        return rows.filter(status=status) if status else rows

    def sent_by(self, shipper: UUID, after: str | None, limit: int, status: str = "") -> list[e.Shipment]:
        return self._all(_after(self._status(m.Shipment.objects.filter(shipper_id=shipper), status), after, limit))

    def carried_by(self, carrier: UUID, after: str | None, limit: int, status: str = "") -> list[e.Shipment]:
        return self._all(_after(self._status(m.Shipment.objects.filter(carrier_id=carrier), status), after, limit))

    def offered_to(self, carrier: UUID, after: str | None, limit: int) -> list[e.Shipment]:
        return self._all(_after(m.Shipment.objects.filter(offered_to=carrier, status=e.OFFERED), after, limit))

    def pool(self, after: str | None, limit: int) -> list[e.Shipment]:
        return self._all(_after(m.Shipment.objects.filter(status=e.UNASSIGNED, carrier_id__isnull=True,
                                                          offered_to__isnull=True), after, limit))

    def of_drivers(self, drivers: list[UUID], after: str | None, limit: int) -> list[e.Shipment]:
        return self._all(_after(m.Shipment.objects.filter(driver_id__in=drivers, status__in=e.LIVE), after,
                                limit))

    def to_person(self, person: UUID, after: str | None, limit: int) -> list[e.Shipment]:
        return self._all(_after(m.Shipment.objects.filter(recipient=person), after, limit))

    def all_to(self, person: UUID) -> list[e.Shipment]:
        return self._all(m.Shipment.objects.filter(recipient=person).order_by("created_at"))


class Steps:
    def add(self, item: e.Step) -> None:
        m.Step.objects.create(id=item.id, **_values(item))

    def of(self, shipment_id: UUID) -> list[e.Step]:
        return [_record(e.Step, r) for r in m.Step.objects.filter(shipment_id=shipment_id).order_by("at", "id")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.carriers = Carriers()
        self.zones = Zones()
        self.drivers = Drivers()
        self.vehicles = Vehicles()
        self.shipments = Shipments()
        self.steps = Steps()
