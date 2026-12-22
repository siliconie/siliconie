"""Positions' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any, keys: dict[str, str] | None = None) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]
        self.keys = keys or {}

    def out(self, row: Any) -> Any:
        return self.entity(**{k: getattr(row, self.keys.get(k, k)) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {self.keys.get(k, k): getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def many(self, ids: Collection[UUID]) -> list[Any]:
        return self.all(self.model.objects.filter(id__in=list(ids)).order_by("id"))

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Jobs(_Rows):
    def of(self, place: UUID, *, archived: bool = False, family: str = "") -> list[e.Job]:
        rows = m.Job.objects.filter(container_id=place, archived=archived)
        if family:
            rows = rows.filter(family__iexact=family)
        return self.all(rows.order_by("title", "id"))


class Positions(_Rows):
    def of(self, place: UUID, *, job: UUID | None = None, unit: UUID | None = None,
           reports_to: UUID | None = None, top: bool = False, statuses: Collection[str] = ()) -> list[e.Position]:
        rows = m.Position.objects.filter(container_id=place)
        if job is not None:
            rows = rows.filter(job_id=job)
        if unit is not None:
            rows = rows.filter(unit_id=unit)
        if reports_to is not None:
            rows = rows.filter(reports_to_id=reports_to)
        if top:
            rows = rows.filter(reports_to_id__isnull=True)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        return self.all(rows.order_by("created_at", "id"))


class Paths(_Rows):
    def of(self, place: UUID) -> list[e.Path]:
        return self.all(m.Path.objects.filter(container_id=place).order_by("id"))

    def touching(self, position_id: UUID) -> list[e.Path]:
        rows = m.Path.objects.filter(Q(from_position_id=position_id) | Q(to_position_id=position_id))
        return self.all(rows.order_by("id"))

    def find(self, from_id: UUID, to_id: UUID) -> e.Path | None:
        return self.out(m.Path.objects.filter(from_position_id=from_id, to_position_id=to_id).first())


class Successors(_Rows):
    def of(self, position_id: UUID) -> list[e.Successor]:
        return self.all(m.Successor.objects.filter(position_id=position_id).order_by("readiness", "created_at"))

    def find(self, position_id: UUID, person_id: UUID) -> e.Successor | None:
        return self.out(m.Successor.objects.filter(position_id=position_id, person_id=person_id).first())

    def of_person(self, person_id: UUID) -> list[e.Successor]:
        return self.all(m.Successor.objects.filter(person_id=person_id).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.jobs = Jobs(m.Job, e.Job)
        self.positions = Positions(m.Position, e.Position)
        self.paths = Paths(m.Path, e.Path, {"from_id": "from_position_id", "to_id": "to_position_id"})
        self.successors = Successors(m.Successor, e.Successor)
