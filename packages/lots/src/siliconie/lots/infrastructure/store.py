"""Lots' records in Django. History entries are only ever added."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _to(cls: Any, row: Any) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Lots:
    def get(self, key: UUID) -> e.Lot | None:
        return _to(e.Lot, m.Lot.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Lot | None:
        return _to(e.Lot, m.Lot.objects.select_for_update().filter(id=key).first())

    def by_code(self, code: str) -> e.Lot | None:
        return _to(e.Lot, m.Lot.objects.filter(code=code).first())

    def add(self, item: e.Lot) -> None:
        m.Lot.objects.create(**_values(item))

    def save(self, item: e.Lot) -> None:
        values = _values(item)
        values.pop("id")
        m.Lot.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, *, status: str = "", product: str = "") -> list[e.Lot]:
        rows = m.Lot.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if product:
            rows = rows.filter(product__icontains=product)
        return [_to(e.Lot, x) for x in rows.order_by("-created_at", "id")[:500]]


class Links:
    def add(self, item: e.Link) -> None:
        m.LotLink.objects.create(**_values(item))

    def parents(self, lot: UUID) -> list[e.Link]:
        return [_to(e.Link, x) for x in m.LotLink.objects.filter(child_id=lot).order_by("id")]

    def children(self, lot: UUID) -> list[e.Link]:
        return [_to(e.Link, x) for x in m.LotLink.objects.filter(parent_id=lot).order_by("id")]


class Events:
    def add(self, item: e.Event) -> None:
        m.LotEvent.objects.create(**_values(item))

    def of(self, lot: UUID) -> list[e.Event]:
        return [_to(e.Event, x) for x in m.LotEvent.objects.filter(lot_id=lot).order_by("seq")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.lots = Lots()
        self.links = Links()
        self.events = Events()
