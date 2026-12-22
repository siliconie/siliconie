"""Goals' records in Django."""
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


class Goals(_Rows):
    def children(self, goal_id: UUID) -> list[e.Goal]:
        return self.all(m.Goal.objects.filter(parent_id=goal_id).order_by("created_at", "id"))

    def page(self, place: UUID, after: str | None, limit: int, *, person: UUID | None = None,
             people: Collection[UUID] | None = None, place_only: bool = False, statuses: Collection[str] = (),
             parent: UUID | None = None, visible: bool = False) -> list[e.Goal]:
        rows = m.Goal.objects.filter(container_id=place)
        if person is not None:
            rows = rows.filter(person_id=person)
        if people is not None:
            rows = rows.filter(person_id__in=list(people))
        if place_only:
            rows = rows.filter(person_id__isnull=True)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if parent is not None:
            rows = rows.filter(parent_id=parent)
        if visible:
            rows = rows.filter(visibility=e.PLACE).exclude(status__in=[e.DRAFT, e.PROPOSED])
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def of_person(self, place: UUID, person_id: UUID) -> list[e.Goal]:
        return self.all(m.Goal.objects.filter(container_id=place, person_id=person_id).order_by("created_at", "id"))

    def everywhere(self, person_id: UUID) -> list[e.Goal]:
        return self.all(m.Goal.objects.filter(person_id=person_id).order_by("created_at", "id"))


class Measures(_Rows):
    def of(self, goal_id: UUID) -> list[e.Measure]:
        return self.all(m.Measure.objects.filter(goal_id=goal_id).order_by("position", "id"))


class Checkins(_Rows):
    def of(self, goal_id: UUID, limit: int = 20) -> list[e.Checkin]:
        return self.all(m.Checkin.objects.filter(goal_id=goal_id).order_by("-at", "-id")[:limit])

    def by_person(self, person_id: UUID) -> list[e.Checkin]:
        return self.all(m.Checkin.objects.filter(by=person_id).order_by("at", "id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.goals = Goals(m.Goal, e.Goal)
        self.measures = Measures(m.Measure, e.Measure)
        self.checkins = Checkins(m.Checkin, e.Checkin)
