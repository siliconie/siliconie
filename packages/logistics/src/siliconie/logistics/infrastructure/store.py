"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, plugin

from siliconie.assets.interface import api as assets
from siliconie.pricing.interface import api as pricing
from siliconie.roster.interface import api as roster

from ..application.ports import DELIVERY, Store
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


# Zones, drivers and vehicles live in pricing, roster and assets; logistics sees them as its own entities.

def _money(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _zone(r: dict) -> e.Zone:
    area = r["area"] or {}
    return e.Zone(id=r["id"], container_id=r["place"], name=r["name"], regions=list(area.get("regions") or []),
                  districts=list(area.get("districts") or []), currency=r["currency"], fee=_money(r["base"]),
                  per_kg=_money(r["per_kg"]), free_over=_money(r["free_over"]), eta_days=r["eta_days"],
                  active=r["active"], surcharges=list(r.get("surcharges") or []))


def _rate(z: e.Zone) -> dict:
    return {"name": z.name, "area": {"regions": z.regions, "districts": z.districts}, "currency": z.currency,
            "base": z.fee, "per_kg": z.per_kg, "free_over": z.free_over, "eta_days": z.eta_days, "active": z.active,
            "surcharges": z.surcharges}


class Zones:
    def get(self, zone_id: UUID) -> e.Zone | None:
        found = pricing.rate(zone_id)
        return _zone(found) if found and found["service"] == DELIVERY else None

    def add(self, item: e.Zone) -> None:
        pricing.add(item.container_id, DELIVERY, _rate(item), rate_id=item.id)

    def save(self, item: e.Zone) -> None:
        pricing.change(item.id, _rate(item))

    def delete(self, zone_id: UUID) -> None:
        pricing.remove(zone_id)

    def of(self, container_id: UUID) -> list[e.Zone]:
        return [_zone(r) for r in pricing.of_place(container_id, DELIVERY)]


DRIVER = "driver"  # the roster skill that makes a crew member one of the place's drivers


def _driver(c: dict) -> e.Driver | None:
    if DRIVER not in c["skills"]:
        return None
    mode = next((s for s in c["skills"] if s in e.MODES), "motorcycle")
    return e.Driver(id=c["id"], container_id=c["place"], person=c["person"], name=c["name"], phone=c["phone"],
                    mode=mode, active=c["active"], created_at=c["created_at"])


def _skills(kept: list[str], mode: str) -> list[str]:
    return [*(s for s in kept if s not in e.MODES), DRIVER, mode]


class Drivers:
    def get(self, driver_id: UUID) -> e.Driver | None:
        found = roster.member(driver_id)
        return _driver(found) if found else None

    def add(self, item: e.Driver) -> None:
        """Puts them on the place's crew as a driver (or makes the crew member they are a driver); ``item.id``
        becomes their crew id."""
        given = {"name": item.name, "phone": item.phone}
        try:
            found = roster.add(item.container_id, item.person, {**given, "skills": _skills([], item.mode)},
                               crew_id=item.id)
        except Conflict:
            crew = next(c for c in roster.of_person(item.person) if c["place"] == item.container_id)
            found = roster.change(crew["id"], {**given, "skills": _skills(crew["skills"], item.mode)})
        item.id = found["id"]

    def save(self, item: e.Driver) -> None:
        crew = roster.member(item.id)
        roster.change(item.id, {"name": item.name, "phone": item.phone, "active": item.active,
                                "skills": _skills(crew["skills"] if crew else [], item.mode)})

    def of(self, container_id: UUID) -> list[e.Driver]:
        return [d for d in map(_driver, roster.of_place(container_id, DRIVER)) if d]

    def of_person(self, person: UUID) -> list[e.Driver]:
        return [d for d in map(_driver, roster.of_person(person)) if d]


_KINDS = {"air": assets.AIRCRAFT, "sea": assets.VESSEL, "inland_water": assets.VESSEL}


def _vehicle(a: dict) -> e.Vehicle:
    return e.Vehicle(id=a["id"], container_id=a["place"], mode=a["mode"], plate=a["identifier"],
                     capacity_kg=_money(a["capacity_kg"]), active=a["active"])


def _asset(v: e.Vehicle, status: str) -> dict:
    return {"kind": _KINDS.get(v.mode, assets.VEHICLE), "name": v.plate or v.mode.replace("_", " ").capitalize(),
            "identifier": v.plate, "mode": v.mode, "capacity_kg": v.capacity_kg,
            "status": status if v.active else assets.RETIRED}


class Vehicles:
    KINDS = [assets.VEHICLE, assets.VESSEL, assets.AIRCRAFT]

    def get(self, vehicle_id: UUID) -> e.Vehicle | None:
        found = assets.asset(vehicle_id)
        return _vehicle(found) if found and found["kind"] in self.KINDS else None

    def add(self, item: e.Vehicle) -> None:
        given = _asset(item, assets.AVAILABLE)
        assets.add(item.container_id, given.pop("kind"), given, asset_id=item.id)

    def save(self, item: e.Vehicle) -> None:
        now = (assets.asset(item.id) or {}).get("status", assets.AVAILABLE)
        assets.change(item.id, _asset(item, assets.AVAILABLE if now == assets.RETIRED else now))

    def of(self, container_id: UUID) -> list[e.Vehicle]:
        return [_vehicle(a) for a in assets.of_place(container_id, self.KINDS)]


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


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.carriers = Carriers()
        self.zones = Zones()
        self.drivers = Drivers()
        self.vehicles = Vehicles()
        self.shipments = Shipments()
