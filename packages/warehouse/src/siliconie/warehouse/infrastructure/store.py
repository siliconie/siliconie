"""Warehouse records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row):
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class Locations:
    def get(self, location_id: UUID) -> e.Location | None:
        r = m.Location.objects.filter(id=location_id).first()
        return _record(e.Location, r) if r else None

    def by_code(self, container_id: UUID, code: str) -> e.Location | None:
        r = m.Location.objects.filter(container_id=container_id, code=code).first()
        return _record(e.Location, r) if r else None

    def add(self, item: e.Location) -> None:
        m.Location.objects.create(id=item.id, **_values(item))

    def of(self, container_id: UUID) -> list[e.Location]:
        rows = m.Location.objects.filter(container_id=container_id, active=True).order_by("code")
        return [_record(e.Location, r) for r in rows]


class Lots:
    def get(self, lot_id: UUID) -> e.Lot | None:
        r = m.Lot.objects.filter(id=lot_id).first()
        return _record(e.Lot, r) if r else None

    def locked(self, lot_id: UUID) -> e.Lot | None:
        r = m.Lot.objects.select_for_update().filter(id=lot_id).first()
        return _record(e.Lot, r) if r else None

    def add(self, item: e.Lot) -> None:
        m.Lot.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Lot) -> None:
        m.Lot.objects.filter(id=item.id).update(**_values(item))

    def of_warehouse(self, place: UUID, client: UUID | None, after: UUID | None, limit: int) -> list[e.Lot]:
        rows = m.Lot.objects.filter(container_id=place, quantity__gt=0)
        if client:
            rows = rows.filter(client_id=client)
        if after:
            rows = rows.filter(id__lt=after)
        return [_record(e.Lot, r) for r in rows.order_by("-id")[:limit]]

    def of_client(self, client: UUID, warehouse: UUID | None) -> list[e.Lot]:
        rows = m.Lot.objects.filter(client_id=client, quantity__gt=0)
        if warehouse:
            rows = rows.filter(container_id=warehouse)
        return [_record(e.Lot, r) for r in rows.order_by("sku", "received_at")[:1000]]

    def by_declaration(self, declaration_id: UUID) -> list[e.Lot]:
        return [_record(e.Lot, r) for r in m.Lot.objects.filter(declaration_id=declaration_id)]


class Movements:
    def add(self, item: e.Movement) -> None:
        m.Movement.objects.create(id=item.id, **_values(item))

    def of_lot(self, lot_id: UUID) -> list[e.Movement]:
        return [_record(e.Movement, r) for r in m.Movement.objects.filter(lot_id=lot_id).order_by("at", "id")]


class Releases:
    def get(self, release_id: UUID) -> e.Release | None:
        r = m.Release.objects.filter(id=release_id).first()
        return _record(e.Release, r) if r else None

    def locked(self, release_id: UUID) -> e.Release | None:
        r = m.Release.objects.select_for_update().filter(id=release_id).first()
        return _record(e.Release, r) if r else None

    def add(self, item: e.Release) -> None:
        m.Release.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Release) -> None:
        m.Release.objects.filter(id=item.id).update(**_values(item))

    def _page(self, rows, status: str, after: UUID | None, limit: int) -> list[e.Release]:
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__lt=after)
        return [_record(e.Release, r) for r in rows.order_by("-id")[:limit]]

    def of_warehouse(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[e.Release]:
        return self._page(m.Release.objects.filter(container_id=place), status, after, limit)

    def of_client(self, client: UUID, status: str, after: UUID | None, limit: int) -> list[e.Release]:
        return self._page(m.Release.objects.filter(client_id=client), status, after, limit)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.locations = Locations()
        self.lots = Lots()
        self.movements = Movements()
        self.releases = Releases()
