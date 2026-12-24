"""Academics' records in Django."""
from __future__ import annotations

from collections.abc import Collection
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


class Periods(_Rows):
    def of(self, place: UUID, *, kind: str = "", parent: UUID | None = None) -> list[e.Period]:
        rows = m.Period.objects.filter(container_id=place)
        if kind:
            rows = rows.filter(kind=kind)
        if parent is not None:
            rows = rows.filter(parent_id=parent)
        return self.all(rows.order_by("start_on", "id"))


class Coded(_Rows):
    def of(self, place: UUID, *, active_only: bool = False) -> list[Any]:
        rows = self.model.objects.filter(container_id=place)
        if active_only:
            rows = rows.filter(active=True)
        return self.all(rows.order_by("code", "id"))

    def by_code(self, place: UUID, code: str) -> Any:
        return self.out(self.model.objects.filter(container_id=place, code=code).first())


class Entries(_Rows):
    def of(self, programme_id: UUID, stage: int | None = None) -> list[e.Entry]:
        rows = m.Entry.objects.filter(programme_id=programme_id)
        if stage is not None:
            rows = rows.filter(stage=stage)
        return self.all(rows.order_by("stage", "position", "id"))

    def find(self, programme_id: UUID, stage: int, subject_id: UUID) -> e.Entry | None:
        return self.out(m.Entry.objects.filter(programme_id=programme_id, stage=stage, subject_id=subject_id).first())

    def using(self, subject_id: UUID) -> int:
        return m.Entry.objects.filter(subject_id=subject_id).count()


class Classes(_Rows):
    def of(self, place: UUID, *, period: UUID | None = None, programme: UUID | None = None,
           stage: int | None = None) -> list[e.ClassGroup]:
        rows = m.ClassGroup.objects.filter(container_id=place)
        if period is not None:
            rows = rows.filter(period_id=period)
        if programme is not None:
            rows = rows.filter(programme_id=programme)
        if stage is not None:
            rows = rows.filter(stage=stage)
        return self.all(rows.order_by("stage", "name", "id"))

    def named(self, period: UUID, name: str) -> e.ClassGroup | None:
        return self.out(m.ClassGroup.objects.filter(period_id=period, name__iexact=name).first())

    def counted(self, *, period: UUID | None = None, programme: UUID | None = None) -> int:
        rows = m.ClassGroup.objects.all()
        if period is not None:
            rows = rows.filter(period_id=period)
        if programme is not None:
            rows = rows.filter(programme_id=programme)
        return rows.count()

    def led_by(self, person: UUID, place: UUID | None = None) -> list[e.ClassGroup]:
        rows = m.ClassGroup.objects.filter(teacher_id=person)
        if place is not None:
            rows = rows.filter(container_id=place)
        return self.all(rows.order_by("name", "id"))


class Teachings(_Rows):
    def of(self, class_id: UUID) -> list[e.Teaching]:
        return self.all(m.Teaching.objects.filter(class_id=class_id).order_by("position", "id"))

    def find(self, class_id: UUID, subject_id: UUID) -> e.Teaching | None:
        return self.out(m.Teaching.objects.filter(class_id=class_id, subject_id=subject_id).first())

    def using(self, subject_id: UUID) -> int:
        return m.Teaching.objects.filter(subject_id=subject_id).count()

    def by_teacher(self, person: UUID) -> list[e.Teaching]:
        return self.all(m.Teaching.objects.filter(teacher_id=person).order_by("class_id", "position"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.periods = Periods(m.Period, e.Period)
        self.programmes = Coded(m.Programme, e.Programme)
        self.subjects = Coded(m.Subject, e.Subject)
        self.entries = Entries(m.Entry, e.Entry)
        self.classes = Classes(m.ClassGroup, e.ClassGroup)
        self.teachings = Teachings(m.Teaching, e.Teaching)
