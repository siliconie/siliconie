"""Kitchen's records in Django, and its dishes from the recipes package."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db.models import F

from siliconie.kernel import plugin
from siliconie.recipes.interface import api as recipes

from ..application.ports import Dishes, Store
from ..domain import entities as e
from . import models as m


def _out(row: Any) -> e.Order | None:
    return e.Order(**{f.name: getattr(row, f.name) for f in fields(e.Order)}) if row is not None else None


def _values(item: e.Order) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Orders:
    def get(self, key: UUID) -> e.Order | None:
        return _out(m.Order.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Order | None:
        return _out(m.Order.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Order) -> None:
        m.Order.objects.create(**_values(item))

    def save(self, item: e.Order) -> None:
        values = _values(item)
        values.pop("id")
        m.Order.objects.filter(id=item.id).update(**values)

    def with_reference(self, place: UUID, reference: str) -> e.Order | None:
        return _out(m.Order.objects.filter(container_id=place, reference=reference).first())

    def of(self, place: UUID, *, statuses: tuple[str, ...] = (), since: datetime | None = None,
           until: datetime | None = None) -> list[e.Order]:
        rows = m.Order.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=statuses)
        if since is not None:
            rows = rows.filter(created_at__gte=since)
        if until is not None:
            rows = rows.filter(created_at__lt=until)
        return [_out(x) for x in rows.order_by("created_at", "number")[:2000]]

    def next_number(self, place: UUID) -> int:
        m.Counter.objects.get_or_create(container_id=place)
        m.Counter.objects.filter(container_id=place).update(last=F("last") + 1)
        return m.Counter.objects.get(container_id=place).last


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.orders = Orders()


@plugin("recipes", default=True)
class RecipeDishes(Dishes):
    def dish(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        return recipes.recipe(place, key)
