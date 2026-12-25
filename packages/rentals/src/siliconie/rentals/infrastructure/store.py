"""Rentals' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, k) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {k: getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Properties(_Rows):
    def of(self, place: UUID) -> list[e.Property]:
        return self.all(m.Property.objects.filter(container_id=place).order_by("name", "id"))


class Units(_Rows):
    def of(self, place: UUID, *, property: UUID | None = None, status: str = "") -> list[e.Unit]:
        rows = m.Unit.objects.filter(container_id=place)
        if property is not None:
            rows = rows.filter(property_id=property)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("name", "id"))


class Leases(_Rows):
    def of(self, place: UUID, *, status: str = "", unit: UUID | None = None) -> list[e.Lease]:
        rows = m.Lease.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if unit is not None:
            rows = rows.filter(unit_id=unit)
        return self.all(rows.order_by("-starts_on", "id")[:500])

    def of_tenant(self, person: UUID) -> list[e.Lease]:
        return self.all(m.Lease.objects.filter(tenant_id=person).order_by("-starts_on", "id")[:100])


class Charges(_Rows):
    def of(self, lease: UUID) -> list[e.Charge]:
        return self.all(m.Charge.objects.filter(lease_id=lease).order_by("due_on", "created_at", "id"))

    def rent_for(self, lease: UUID, period: str) -> e.Charge | None:
        return self.out(m.Charge.objects.filter(lease_id=lease, kind=e.RENT, period=period).first())

    def of_place(self, place: UUID, *, period: str = "", status: str = "") -> list[e.Charge]:
        rows = m.Charge.objects.filter(container_id=place)
        if period:
            rows = rows.filter(period=period)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("due_on", "id")[:1000])


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.properties = Properties(m.Property, e.Property)
        self.units = Units(m.Unit, e.Unit)
        self.leases = Leases(m.Lease, e.Lease)
        self.charges = Charges(m.Charge, e.Charge)
