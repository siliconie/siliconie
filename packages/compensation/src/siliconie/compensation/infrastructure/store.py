"""Compensation's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import date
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


def _paged(rows: Any, after: str | None, limit: int) -> Any:
    if after:
        rows = rows.filter(id__lt=after)
    return rows.order_by("-id")[:limit]


class Lines(_Rows):
    def of(self, place: UUID, person: UUID) -> list[e.Line]:
        return self.all(m.Line.objects.filter(container_id=place, person_id=person).order_by("start_on", "id"))

    def on(self, place: UUID, person: UUID, day: date) -> list[e.Line]:
        rows = m.Line.objects.filter(container_id=place, person_id=person, start_on__lte=day).filter(
            Q(end_on__isnull=True) | Q(end_on__gte=day)).exclude(kind=e.BONUS, start_on__lt=day)
        return self.all(rows.order_by("kind", "start_on", "id"))

    def of_place(self, place: UUID, day: date) -> list[e.Line]:
        rows = m.Line.objects.filter(container_id=place, start_on__lte=day).filter(
            Q(end_on__isnull=True) | Q(end_on__gte=day)).exclude(kind=e.BONUS)
        return self.all(rows.order_by("person_id", "id")[:20000])

    def everywhere(self, person: UUID) -> list[e.Line]:
        return self.all(m.Line.objects.filter(person_id=person).order_by("id"))


class Changes(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, status: str = "", person: UUID | None = None,
             proposed_by: UUID | None = None) -> list[e.Change]:
        rows = m.Change.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if person is not None:
            rows = rows.filter(person_id=person)
        if proposed_by is not None:
            rows = rows.filter(proposed_by=proposed_by)
        return self.all(_paged(rows, after, limit))

    def everywhere(self, person: UUID) -> list[e.Change]:
        return self.all(m.Change.objects.filter(person_id=person).order_by("id"))


class Plans(_Rows):
    def of(self, place: UUID, *, status: str = "") -> list[e.Plan]:
        rows = m.Plan.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("name", "id")[:500])


class Benefits(_Rows):
    def of(self, place: UUID, *, plan: UUID | None = None, person: UUID | None = None,
           status: str = "") -> list[e.Benefit]:
        rows = m.Benefit.objects.filter(container_id=place)
        if plan is not None:
            rows = rows.filter(plan_id=plan)
        if person is not None:
            rows = rows.filter(person_id=person)
        if status:
            rows = rows.filter(status=status)
        return self.all(rows.order_by("id")[:5000])

    def everywhere(self, person: UUID) -> list[e.Benefit]:
        return self.all(m.Benefit.objects.filter(person_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.lines = Lines(m.Line, e.Line)
        self.changes = Changes(m.Change, e.Change)
        self.plans = Plans(m.Plan, e.Plan)
        self.benefits = Benefits(m.Benefit, e.Benefit)
