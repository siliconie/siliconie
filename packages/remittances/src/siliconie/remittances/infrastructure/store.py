"""Remittances' records in Django, and the place tree from the container package."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import plugin

from ..application.ports import Places, Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Rules:
    def get(self, key: UUID) -> e.Rule | None:
        return _out(e.Rule, m.Rule.objects.filter(id=key).first())

    def add(self, item: e.Rule) -> None:
        m.Rule.objects.create(**_values(item))

    def save(self, item: e.Rule) -> None:
        values = _values(item)
        values.pop("id")
        m.Rule.objects.filter(id=item.id).update(**values)

    def of(self, places: list[UUID]) -> list[e.Rule]:
        return [_out(e.Rule, x) for x in m.Rule.objects.filter(container_id__in=places).order_by("name", "id")]


class Remittances:
    def get(self, key: UUID) -> e.Remittance | None:
        return _out(e.Remittance, m.Remittance.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Remittance | None:
        return _out(e.Remittance, m.Remittance.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Remittance) -> None:
        m.Remittance.objects.create(**_values(item))

    def save(self, item: e.Remittance) -> None:
        values = _values(item)
        values.pop("id")
        m.Remittance.objects.filter(id=item.id).update(**values)

    def open_for(self, sender: UUID, recipient: UUID, month: date) -> e.Remittance | None:
        return _out(e.Remittance, m.Remittance.objects.filter(container_id=sender, recipient_id=recipient, month=month)
                    .exclude(status=e.CANCELLED).first())

    def _list(self, rows: Any, month: date | None, status: str) -> list[e.Remittance]:
        if month is not None:
            rows = rows.filter(month=month)
        if status:
            rows = rows.filter(status=status)
        return [_out(e.Remittance, x) for x in rows.order_by("-month", "created_at")[:500]]

    def sent(self, sender: UUID, *, month: date | None = None, status: str = "") -> list[e.Remittance]:
        return self._list(m.Remittance.objects.filter(container_id=sender), month, status)

    def received(self, recipient: UUID, *, month: date | None = None, status: str = "") -> list[e.Remittance]:
        return self._list(m.Remittance.objects.filter(recipient_id=recipient), month, status)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.rules = Rules()
        self.remittances = Remittances()


@plugin("container", default=True)
class ContainerPlaces(Places):
    def ancestors(self, place: UUID) -> list[UUID]:
        return [c.id for c in reversed(containers.ancestors(place))]

    def names(self, ids: list[UUID]) -> dict[UUID, str]:
        return containers.names(ids)
