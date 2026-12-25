"""Bookings' records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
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

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Services(_Rows):
    def of(self, place: UUID, *, status: str = "") -> list[e.Service]:
        rows = m.Service.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("name", "id"))


class Resources(_Rows):
    def of(self, place: UUID, *, status: str = "") -> list[e.Resource]:
        rows = m.Resource.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("name", "id"))


class Blocks(_Rows):
    def of(self, resource: UUID, since: datetime, until: datetime) -> list[e.Block]:
        return self.all(m.Block.objects.filter(resource_id=resource, starts_at__lt=until, ends_at__gt=since)
                        .order_by("starts_at", "id"))


class Bookings(_Rows):
    def taking(self, resource: UUID, since: datetime, until: datetime) -> list[e.Booking]:
        return self.all(m.Booking.objects.filter(resource_id=resource, status__in=e.TAKEN, starts_at__lt=until,
                                                 ends_at__gt=since).order_by("starts_at", "id"))

    def of(self, place: UUID, since: datetime | None, until: datetime | None, *, status: str = "",
           resource: UUID | None = None) -> list[e.Booking]:
        rows = m.Booking.objects.filter(container_id=place)
        if since is not None:
            rows = rows.filter(ends_at__gt=since)
        if until is not None:
            rows = rows.filter(starts_at__lt=until)
        if status:
            rows = rows.filter(status=status)
        if resource is not None:
            rows = rows.filter(resource_id=resource)
        return self.all(rows.order_by("starts_at", "id")[:500])

    def of_person(self, place: UUID, person: UUID) -> list[e.Booking]:
        return self.all(m.Booking.objects.filter(container_id=place, person_id=person)
                        .order_by("-starts_at", "id")[:100])

    def any_for_service(self, service: UUID) -> bool:
        return m.Booking.objects.filter(service_id=service).exists()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.services = Services(m.Service, e.Service)
        self.resources = Resources(m.Resource, e.Resource)
        self.blocks = Blocks(m.Block, e.Block)
        self.bookings = Bookings(m.Booking, e.Booking)
