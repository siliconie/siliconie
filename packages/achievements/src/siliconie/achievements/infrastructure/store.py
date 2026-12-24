"""Achievements' records in Django."""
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

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Badges(_Rows):
    def of(self, place: UUID) -> list[e.Badge]:
        return self.all(m.Badge.objects.filter(container_id=place).order_by("name", "id"))

    def by_code(self, place: UUID, code: str) -> e.Badge | None:
        return self.out(m.Badge.objects.filter(container_id=place, code=code).first())


class Progresses(_Rows):
    def find(self, place: UUID, person: UUID) -> e.Progress | None:
        return self.out(m.Progress.objects.filter(container_id=place, person_id=person).first())

    def top(self, place: UUID, limit: int) -> list[e.Progress]:
        return self.all(m.Progress.objects.filter(container_id=place).order_by("-xp", "id")[:limit])

    def of_person(self, person: UUID) -> list[e.Progress]:
        return self.all(m.Progress.objects.filter(person_id=person))


class Awards(_Rows):
    def has(self, place: UUID, person: UUID, key: str) -> bool:
        return m.Award.objects.filter(container_id=place, person_id=person, key=key).exists()

    def of(self, place: UUID, person: UUID, limit: int) -> list[e.Award]:
        return self.all(m.Award.objects.filter(container_id=place, person_id=person).order_by("-at", "-id")[:limit])

    def of_person(self, person: UUID) -> list[e.Award]:
        return self.all(m.Award.objects.filter(person_id=person).order_by("at"))

    def forget(self, person: UUID) -> int:
        return m.Award.objects.filter(person_id=person).delete()[0]


class Earnings(_Rows):
    def of(self, place: UUID, person: UUID) -> list[e.Earned]:
        return self.all(m.Earned.objects.filter(container_id=place, person_id=person).order_by("at", "id"))

    def find(self, badge: UUID, person: UUID) -> e.Earned | None:
        return self.out(m.Earned.objects.filter(badge_id=badge, person_id=person).first())

    def count(self, badge: UUID) -> int:
        return m.Earned.objects.filter(badge_id=badge).count()

    def of_person(self, person: UUID) -> list[e.Earned]:
        return self.all(m.Earned.objects.filter(person_id=person))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.badges = Badges(m.Badge, e.Badge)
        self.progress = Progresses(m.Progress, e.Progress)
        self.awards = Awards(m.Award, e.Award)
        self.earned = Earnings(m.Earned, e.Earned)
